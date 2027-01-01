package com.huxuh.macro;

import android.accessibilityservice.AccessibilityService;
import android.accessibilityservice.GestureDescription;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.PixelFormat;
import android.graphics.Rect;
import android.graphics.Typeface;
import android.graphics.Bitmap;
import android.graphics.BitmapFactory;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.LayerDrawable;
import android.graphics.drawable.BitmapDrawable;
import android.graphics.RectF;
import android.view.accessibility.AccessibilityNodeInfo;
import android.view.accessibility.AccessibilityWindowInfo;
import android.widget.ImageView;
import java.io.ByteArrayOutputStream;
import android.util.Base64;
import android.os.Build;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.util.DisplayMetrics;
import android.util.TypedValue;
import android.view.Display;
import android.view.Gravity;
import android.view.MotionEvent;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowManager;
import android.view.accessibility.AccessibilityEvent;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.TextView;
import android.hardware.HardwareBuffer;
import android.text.InputType;
import android.widget.EditText;
import android.widget.Toast;
import android.app.ActivityManager;
import android.content.ComponentName;
import android.provider.Settings;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.List;

/**
 * huXuh's Macro 手机版 · 无障碍服务：
 *  - 通过 dispatchGesture 在任意 App 上执行点击 / 长按 / 滑动（连点 + 宏回放）；
 *  - 用 TYPE_ACCESSIBILITY_OVERLAY 显示悬浮球 / 控制面板（无需额外的悬浮窗权限）；
 *  - 全屏取点悬浮层、全屏录制悬浮层（录制时手势只画在悬浮层上，不传给下面的 App）；
 *  - 通过 MainActivity.postEvent 把状态同步给 WebView 里的手机端界面。
 */
public class HuXuhAccessibilityService extends AccessibilityService {
    private static volatile HuXuhAccessibilityService sInstance;

    public static HuXuhAccessibilityService get() { return sInstance; }
    public static boolean isReady() { return sInstance != null; }

    static final int C_ACCENT = Color.parseColor("#B8E356");
    static final int C_ON_ACCENT = Color.parseColor("#17210A");
    static final int C_DANGER = Color.parseColor("#E86850");
    static final int C_ON_DANGER = Color.parseColor("#14161A");
    static final int C_TEXT = Color.parseColor("#EDEAE2");
    static final int C_TEXT2 = Color.parseColor("#B5B1A8");
    static final int C_CARD = Color.parseColor("#24272A");
    static final int C_CARD2 = Color.parseColor("#2B2E32");
    static final int C_LINE = Color.parseColor("#33EDEAE2");

    Handler handler;
    WindowManager wm;
    SharedPreferences prefs;

    int screenW = 1080, screenH = 1920;
    float density = 3f;

    // 悬浮球 / 面板
    boolean ballEnabled = true;
    View ballView;
    WindowManager.LayoutParams ballParams;
    LinearLayout panelView;
    int ballX = 12, ballY = 400;
    boolean panelOpen = false;

    // 状态事件序号：JS 只接受更新的状态，避免异步事件乱序
    volatile long stateSeq = 0;

    // 连点状态
    JSONObject clickerCfg = new JSONObject();
    volatile boolean ckRunning = false, ckPaused = false, ckDelayPhase = false;
    volatile int ckCount = 0;
    volatile long ckElapsed = 0;
    long ckStartAt = 0, ckPausedTotal = 0, ckPausedAt = 0, ckNextAt = 0, ckPausedElapsed = 0, ckRemaining = 0, ckDelayLeft = 0, ckDelayStart = 0;
    long ckLastEmit = 0;
    final Runnable ckRunnable = new Runnable() { @Override public void run() { ckTick(); } };
    Runnable ckDelayRunnable;

    // 回放状态
    JSONObject pbCfg = new JSONObject();
    JSONArray pbEvents = new JSONArray();
    volatile boolean pbActive = false, pbPaused = false;
    volatile int pbIdx = 0, pbTotal = 0, pbLoop = 0;
    volatile String pbName = "";
    long pbLoopStartWall = 0, pbElapsed = 0, pbDuration = 0, pbOffset = 0, pbGap = 0, pbLastEmit = 0;
    double pbSpeed = 1;
    int pbLoops = 1;
    boolean pbForever = false;
    final List<Runnable> pbRunnables = new ArrayList<Runnable>();

    // 录制状态
    volatile boolean recActive = false;
    volatile int recCount = 0;
    long recStartAt = 0;
    JSONArray recEvents = new JSONArray();
    View recordView;
    TextView recStatus;
    float recDownX, recDownY;
    long recDownT;
    boolean recMoved, recHasDown;

    // 取点悬浮层 & AI 悬浮输入层
    View pickerView;
    View aiPromptView;
    volatile boolean aiBusy = false;
    volatile String aiStatusText = "";

    // 常驻点位圆圈标记层（永远 FLAG_NOT_TOUCHABLE，绝不挡点击）
    View markerView;
    JSONArray markerPoints = new JSONArray();
    String markerMultiMode = "sequence";
    boolean markerEnabled = true;
    final ArrayList<float[]> markerPulses = new ArrayList<float[]>();

    // 可配置 / 可缩放 / 原地刷新的悬浮小窗
    int panelW = 0, panelX = -1, panelY = -1;
    int ckPointIdx = 0;
    int ckCyclesDone = 0;

    // 并联电路开关：总开关 masterPowerOn + 支路 brClicker / brMacro / brScripts（与 WebView 和 SharedPreferences 同步）
    volatile boolean masterPowerOn = true, brClicker = true, brMacro = true, brScripts = true, brUnified = false;
    WindowManager.LayoutParams panelLp;
    String lastBuiltPanelKey = "";
    String lastOverlayCfgRaw = "";
    String lastPanelUiSig = "";
    JSONObject overlayCfg = new JSONObject();
    String secCollapsedRaw = "";
    final java.util.HashMap<String, TextView> pBtns = new java.util.HashMap<String, TextView>();
    final java.util.HashMap<String, View> pSecs = new java.util.HashMap<String, View>();
    final java.util.HashMap<String, View> pBodies = new java.util.HashMap<String, View>();
    TextView pStatus;

    // 极简图标胶囊（三角开始 / 方块停止 + 急停 + 展开）
    LinearLayout miniBarView;
    WindowManager.LayoutParams miniLp;
    int miniX = -1, miniY = -1;
    IconView miniPlayIcon, miniEstIcon, miniExpIcon;
    final int[] lastMiniPlayKind = new int[] { -1 };

    // 脚本选择小列表 & 试按闪光层
    View scriptListView;
    View flashView;

    // 断点续接：保存上次停止/急停/暂停时的回放位置
    JSONObject pbCheckpoint = null;
    long pbBaseAt = 0, pbLoopDur = 0;
    String recAppPkg = "";

    // 手势执行期间让悬浮控件临时触摸穿透（视觉不变、零闪烁），避免连点点到小窗自身按钮
    final java.util.HashSet<Integer> touchTokens = new java.util.HashSet<Integer>();
    int nextTouchToken = 1;

    // 纯几何线性图标 View：播放三角 / 停止方块 / 暂停双竖 / 急停八边形 / 展开 / 拖拽点阵
    static final int ICON_PLAY = 1, ICON_STOP = 2, ICON_PAUSE = 3, ICON_ESTOP = 4, ICON_EXPAND = 5, ICON_GRIP = 6;
    static class IconView extends View {
        int kind = ICON_PLAY; int color = Color.WHITE; int strokeOnly = 0;
        public IconView(android.content.Context c) { super(c); }
        void setKind(int k) { if (this.kind != k) { this.kind = k; invalidate(); } }
        void setColor(int c) { if (this.color != c) { this.color = c; invalidate(); } }
        @Override protected void onDraw(Canvas canvas) {
            super.onDraw(canvas);
            float w = getWidth(), h = getHeight();
            float cx = w / 2f, cy = h / 2f, r = Math.min(w, h) * 0.36f;
            Paint p = new Paint(Paint.ANTI_ALIAS_FLAG);
            p.setColor(color); p.setStyle(Paint.Style.FILL);
            if (kind == ICON_PLAY) {
                Path path = new Path(); path.moveTo(cx - r * 0.75f, cy - r); path.lineTo(cx + r, cy); path.lineTo(cx - r * 0.75f, cy + r); path.close();
                canvas.drawPath(path, p);
            } else if (kind == ICON_STOP) {
                canvas.drawRoundRect(new RectF(cx - r * 0.85f, cy - r * 0.85f, cx + r * 0.85f, cy + r * 0.85f), r * 0.22f, r * 0.22f, p);
            } else if (kind == ICON_PAUSE) {
                float bw = r * 0.5f; canvas.drawRect(cx - r * 0.8f, cy - r, cx - r * 0.8f + bw, cy + r, p); canvas.drawRect(cx + r * 0.8f - bw, cy - r, cx + r * 0.8f, cy + r, p);
            } else if (kind == ICON_ESTOP) {
                p.setStyle(Paint.Style.STROKE); p.setStrokeWidth(Math.max(2f, r * 0.22f)); p.setColor(color);
                canvas.drawRoundRect(new RectF(cx - r * 0.95f, cy - r * 0.95f, cx + r * 0.95f, cy + r * 0.95f), r * 0.3f, r * 0.3f, p);
                canvas.drawRoundRect(new RectF(cx - r * 0.4f, cy - r * 0.4f, cx + r * 0.4f, cy + r * 0.4f), r * 0.1f, r * 0.1f, p);
            } else if (kind == ICON_EXPAND) {
                p.setStyle(Paint.Style.STROKE); p.setStrokeWidth(Math.max(2f, r * 0.2f));
                canvas.drawLine(cx - r * 0.7f, cy, cx + r * 0.7f, cy, p); canvas.drawLine(cx + r * 0.15f, cy - r * 0.55f, cx + r * 0.7f, cy, p); canvas.drawLine(cx + r * 0.15f, cy + r * 0.55f, cx + r * 0.7f, cy, p);
            } else if (kind == ICON_GRIP) {
                float d = r * 0.2f;
                for (int i = -1; i <= 1; i++) { canvas.drawCircle(cx - r * 0.35f, cy + i * r * 0.5f, d, p); canvas.drawCircle(cx + r * 0.35f, cy + i * r * 0.5f, d, p); }
            }
        }
    }

    @Override
    protected void onServiceConnected() {
        super.onServiceConnected();
        sInstance = this;
        handler = new Handler(Looper.getMainLooper());
        wm = (WindowManager) getSystemService(WINDOW_SERVICE);
        prefs = getSharedPreferences("huxuh_prefs", Context.MODE_PRIVATE);
        refreshMetrics();
        ballEnabled = prefs.getBoolean("ball_enabled", true);
        ballX = prefs.getInt("ball_x", dp(6));
        ballY = prefs.getInt("ball_y", (int) (screenH * 0.32f));
        panelW = prefs.getInt("panel_w", dp(220));
        panelX = prefs.getInt("panel_x", -1);
        panelY = prefs.getInt("panel_y", -1);
        lastOverlayCfgRaw = prefs.getString("overlay_cfg", "{}");
        try { overlayCfg = new JSONObject(lastOverlayCfgRaw); } catch (Exception e) { overlayCfg = new JSONObject(); lastOverlayCfgRaw = overlayCfg.toString(); }
        restorePowerFlags();
        pbCheckpoint = parseJson(prefs.getString("pb_checkpoint", ""));
        markerEnabled = overlayCfg.optBoolean("showPointMarks", true);
        applyModeVisibility();
        syncMarkersFromCfg();
        sendState();
        JSONObject o = new JSONObject();
        try { o.put("enabled", true); } catch (Exception e) {}
        MainActivity.postEvent("service", o);
    }

    @Override public void onAccessibilityEvent(AccessibilityEvent event) {}
    @Override public void onInterrupt() {}

    @Override
    public boolean onUnbind(Intent intent) {
        cleanup();
        return super.onUnbind(intent);
    }

    @Override
    public void onDestroy() {
        cleanup();
        super.onDestroy();
    }

    void cleanup() {
        if (handler != null) {
            stopClickerInternal(false);
            stopPlaybackInternal(false);
            if (recActive) stopRecordInternal(false);
        }
        removeView(ballView); ballView = null;
        removeView(panelView); panelView = null;
        removeView(pickerView); pickerView = null;
        removeView(recordView); recordView = null;
        removeView(aiPromptView); aiPromptView = null;
        removeView(miniBarView); miniBarView = null;
        removeView(markerView); markerView = null;
        removeView(scriptListView); scriptListView = null;
        removeView(flashView); flashView = null;
        recStatus = null;
        if (sInstance == this) sInstance = null;
        JSONObject o = new JSONObject();
        try { o.put("enabled", false); } catch (Exception e) {}
        MainActivity.postEvent("service", o);
    }

    void refreshMetrics() {
        try {
            DisplayMetrics dm = new DisplayMetrics();
            Display d = wm.getDefaultDisplay();
            d.getRealMetrics(dm);
            screenW = dm.widthPixels; screenH = dm.heightPixels;
            density = dm.density > 0 ? dm.density : 1f;
        } catch (Exception e) {
            DisplayMetrics dm2 = getResources().getDisplayMetrics();
            screenW = dm2.widthPixels; screenH = dm2.heightPixels; density = dm2.density > 0 ? dm2.density : 1f;
        }
    }

    int dp(float v) { return Math.round(v * density); }

    double round4(double v) { return Math.round(v * 10000.0) / 10000.0; }

    JSONObject parseJson(String s) {
        try { return s == null ? null : new JSONObject(s); } catch (Exception e) { return null; }
    }

    void toast(String msg) {
        try { Toast.makeText(this, msg, Toast.LENGTH_SHORT).show(); } catch (Exception e) {}
    }

    void removeView(View v) {
        if (v == null) return;
        try { if (v.getParent() != null || v.isAttachedToWindow()) wm.removeView(v); } catch (Exception e) {}
    }

    WindowManager.LayoutParams lpExact(int w, int h, int x, int y) {
        WindowManager.LayoutParams p = new WindowManager.LayoutParams(w, h,
                WindowManager.LayoutParams.TYPE_ACCESSIBILITY_OVERLAY,
                WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE | WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN,
                PixelFormat.TRANSLUCENT);
        p.gravity = Gravity.TOP | Gravity.START;
        p.x = x; p.y = y;
        return p;
    }

    WindowManager.LayoutParams lpFull() {
        WindowManager.LayoutParams p = new WindowManager.LayoutParams(
                WindowManager.LayoutParams.MATCH_PARENT, WindowManager.LayoutParams.MATCH_PARENT,
                WindowManager.LayoutParams.TYPE_ACCESSIBILITY_OVERLAY,
                WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE | WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN | WindowManager.LayoutParams.FLAG_LAYOUT_NO_LIMITS,
                PixelFormat.TRANSLUCENT);
        p.gravity = Gravity.TOP | Gravity.START;
        return p;
    }

    // ======================= 手势（自动触摸穿透：手势不会误点小窗自身） =======================
    void setOverlaysTouchBlocked(boolean block) {
        View[] vs = new View[] { panelView, miniBarView, ballView };
        for (View v : vs) {
            if (v == null || !v.isAttachedToWindow()) continue;
            try {
                WindowManager.LayoutParams lp = (WindowManager.LayoutParams) v.getLayoutParams();
                int nf = block ? (lp.flags | WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE) : (lp.flags & ~WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE);
                if (nf != lp.flags) { lp.flags = nf; wm.updateViewLayout(v, lp); }
            } catch (Exception ignored) {}
        }
    }

    void releaseTouchToken(int token) {
        boolean restore = false;
        synchronized (touchTokens) {
            touchTokens.remove(token);
            if (touchTokens.isEmpty()) restore = true;
        }
        if (restore) {
            if (Looper.myLooper() == Looper.getMainLooper()) setOverlaysTouchBlocked(false);
            else if (handler != null) handler.post(new Runnable() { @Override public void run() { synchronized (touchTokens) { if (!touchTokens.isEmpty()) return; } setOverlaysTouchBlocked(false); } });
        }
    }

    // 面板/小球/极简条任何时刻都必须能接住用户手指：绝不切 FLAG_NOT_TOUCHABLE（否则用户点停止时手指会穿透进游戏）。
    // 防自点改为「开始任务时自动避开点位」：只改窗口位置参数，不 remove/add View，绝不闪烁。
    void ensureOverlaysTouchable() {
        View[] vs = new View[] { panelView, miniBarView, ballView };
        for (View v : vs) {
            if (v == null || !v.isAttachedToWindow()) continue;
            try {
                WindowManager.LayoutParams lp = (WindowManager.LayoutParams) v.getLayoutParams();
                if ((lp.flags & WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE) != 0) {
                    lp.flags = lp.flags & ~WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE;
                    wm.updateViewLayout(v, lp);
                }
            } catch (Exception ignored) {}
        }
    }

    boolean dispatchSafe(final GestureDescription gd, long durationMs) {
        if (handler == null) return false;
        try { return dispatchGesture(gd, null, null); } catch (Exception e) { return false; }
    }

    boolean rectHitsPoints(int rx, int ry, int rw, int rh, ArrayList<float[]> pts) {
        int pad = dp(34);
        for (int i = 0; i < pts.size(); i++) {
            float[] p = pts.get(i);
            if (p[0] >= rx - pad && p[0] <= rx + rw + pad && p[1] >= ry - pad && p[1] <= ry + rh + pad) return true;
        }
        return false;
    }

    int[] bestFreePos(int w, int h, ArrayList<float[]> pts) {
        int m = dp(10), top = dp(56), bot = Math.max(top + h, screenH - dp(84));
        int[][] cand = {
            { screenW - w - m, top }, { m, top },
            { screenW - w - m, bot - h }, { m, bot - h },
            { (screenW - w) / 2, top }, { (screenW - w) / 2, bot - h },
            { m, (screenH - h) / 2 }, { screenW - w - m, (screenH - h) / 2 }
        };
        int best = 0; double bestScore = -1;
        for (int i = 0; i < cand.length; i++) {
            int cx = Math.max(0, Math.min(Math.max(0, screenW - w), cand[i][0]));
            int cy = Math.max(0, Math.min(Math.max(0, screenH - h), cand[i][1]));
            double minD = Double.MAX_VALUE;
            for (int j = 0; j < pts.size(); j++) {
                float[] p = pts.get(j);
                double dx = Math.max(0, Math.max(cx - p[0], p[0] - (cx + w)));
                double dy = Math.max(0, Math.max(cy - p[1], p[1] - (cy + h)));
                minD = Math.min(minD, Math.hypot(dx, dy));
            }
            if (minD == Double.MAX_VALUE) minD = 99999;
            if (!rectHitsPoints(cx, cy, w, h, pts)) minD += 10000;
            if (minD > bestScore) { bestScore = minD; best = i; }
        }
        int bx = Math.max(0, Math.min(Math.max(0, screenW - w), cand[best][0]));
        int by = Math.max(0, Math.min(Math.max(0, screenH - h), Math.max(dp(40), cand[best][1])));
        return new int[] { bx, by };
    }

    void autoDodgeOverlays(final ArrayList<float[]> pts) {
        if (handler == null || wm == null || pts == null || pts.isEmpty()) return;
        handler.post(new Runnable() { @Override public void run() {
            ensureOverlaysTouchable();
            refreshMetrics();
            if (panelView != null && panelOpen && panelLp != null) {
                int pw = panelLp.width > 0 ? panelLp.width : panelWidth();
                int ph = panelView.getHeight() > 0 ? panelView.getHeight() : dp(320);
                if (rectHitsPoints(panelLp.x, panelLp.y, pw, ph, pts)) {
                    int[] pos = bestFreePos(pw, ph, pts);
                    panelLp.x = pos[0]; panelLp.y = pos[1]; panelX = pos[0]; panelY = pos[1];
                    try { wm.updateViewLayout(panelView, panelLp); } catch (Exception e) {}
                }
            }
            if (miniBarView != null && miniLp != null) {
                if (rectHitsPoints(miniLp.x, miniLp.y, miniLp.width, miniLp.height, pts)) {
                    int[] pos = bestFreePos(miniLp.width, miniLp.height, pts);
                    miniLp.x = pos[0]; miniLp.y = pos[1]; miniX = pos[0]; miniY = pos[1];
                    try { wm.updateViewLayout(miniBarView, miniLp); } catch (Exception e) {}
                }
            }
        } });
    }

    ArrayList<float[]> playbackSamplePoints() {
        ArrayList<float[]> out = new ArrayList<float[]>();
        try {
            int step = Math.max(1, pbEvents.length() / 48);
            for (int i = 0; i < pbEvents.length() && out.size() < 48; i += step) {
                JSONObject e = pbEvents.optJSONObject(i); if (e == null) continue;
                String tp = e.optString("type", "tap");
                if ("wait".equals(tp)) continue;
                float x = (float) (e.optDouble("tap".equals(tp) ? "x" : "x1", 0.5) * screenW);
                float y = (float) (e.optDouble("tap".equals(tp) ? "y" : "y1", 0.5) * screenH);
                out.add(new float[] { x, y });
            }
        } catch (Exception e) {}
        return out;
    }

    boolean tap(float x, float y, long ms) {
        try {
            long dur = Math.max(24, ms);
            Path p = new Path(); p.moveTo(Math.max(0, x), Math.max(0, y));
            GestureDescription gd = new GestureDescription.Builder().addStroke(new GestureDescription.StrokeDescription(p, 0, dur)).build();
            return dispatchSafe(gd, dur);
        } catch (Exception e) { return false; }
    }

    boolean swipe(float x1, float y1, float x2, float y2, long durMs) {
        try {
            long dur = Math.max(20, durMs);
            Path p = new Path(); p.moveTo(Math.max(0, x1), Math.max(0, y1)); p.lineTo(Math.max(0, x2), Math.max(0, y2));
            GestureDescription gd = new GestureDescription.Builder().addStroke(new GestureDescription.StrokeDescription(p, 0, dur)).build();
            return dispatchSafe(gd, dur);
        } catch (Exception e) { return false; }
    }

    // 多个 Stroke 放进同一个 GestureDescription = 真正同时按下多个点位
    boolean multiStroke(ArrayList<float[]> pts, long ms) {
        try {
            long dur = Math.max(24, ms);
            GestureDescription.Builder b = new GestureDescription.Builder();
            for (int i = 0; i < pts.size(); i++) {
                float[] p = pts.get(i);
                Path path = new Path(); path.moveTo(Math.max(0, p[0]), Math.max(0, p[1]));
                b.addStroke(new GestureDescription.StrokeDescription(path, 0, dur));
            }
            return dispatchSafe(b.build(), dur);
        } catch (Exception e) { return false; }
    }

    // 试按：临时隐藏全部悬浮层，在真实目标 App 上点一下，并在落点画一个扩散环让用户看清反馈
    public void testTap(final float px, final float py) {
        if (handler == null) return;
        handler.post(new Runnable() { @Override public void run() { testTapInternal(px, py); } });
    }
    void testTapInternal(final float px, final float py) {
        if (wm == null || handler == null) return;
        // 试按时同时把取点层暂时隐藏，让用户亲眼看到下面的 App 响应
        View pv = pickerView; final View hidePicker = pv; final View hidePanel = panelView; final View hideMini = miniBarView;
        try { if (hidePicker != null) hidePicker.setVisibility(View.INVISIBLE); } catch (Exception e) {}
        try { if (hidePanel != null) hidePanel.setVisibility(View.INVISIBLE); } catch (Exception e) {}
        try { if (hideMini != null) hideMini.setVisibility(View.INVISIBLE); } catch (Exception e) {}
        tap(px, py, 32);
        final View ring = new View(this) {
            long t0 = SystemClock.uptimeMillis();
            @Override protected void onDraw(Canvas canvas) {
                long age = SystemClock.uptimeMillis() - t0;
                float k = Math.min(1f, age / 360f);
                Paint p = new Paint(Paint.ANTI_ALIAS_FLAG); p.setStyle(Paint.Style.STROKE); p.setStrokeWidth(dp(2.5f));
                p.setColor(Color.argb(Math.round(230 * (1 - k)), 184, 227, 86));
                canvas.drawCircle(px, py, dp(12 + 26 * k), p);
                if (k < 1f) postInvalidateDelayed(32);
            }
        };
        WindowManager.LayoutParams rlp = lpFull(); rlp.flags |= WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE;
        flashView = ring;
        try { wm.addView(ring, rlp); } catch (Exception e) {}
        handler.postDelayed(new Runnable() { @Override public void run() {
            removeView(ring); if (flashView == ring) flashView = null;
            try { if (hidePicker != null) hidePicker.setVisibility(View.VISIBLE); } catch (Exception e) {}
            try { if (hidePanel != null) hidePanel.setVisibility(View.VISIBLE); } catch (Exception e) {}
            try { if (hideMini != null) hideMini.setVisibility(View.VISIBLE); } catch (Exception e) {}
        } }, 320);
    }

    // ======================= 并联支路开关（原生层兜底） =======================
    String partLabel(String part) {
        if ("clicker".equals(part)) return "连点支路";
        if ("scripts".equals(part)) return "脚本支路";
        if ("unified".equals(part)) return "统一触发支路";
        return "宏支路";
    }

    boolean branchFlagOn(String part) {
        if ("clicker".equals(part)) return brClicker;
        if ("scripts".equals(part)) return brScripts;
        if ("unified".equals(part)) return brUnified;
        return brMacro;
    }

    String playbackBranchOf(JSONObject cfg) { return cfg != null ? cfg.optString("branch", "macro") : "macro"; }

    boolean canNativeStart(String part, boolean toastReason) {
        if (!masterPowerOn) { if (toastReason) toast("总开关已关闭 · 先打开总开关"); return false; }
        if (!branchFlagOn(part)) { if (toastReason) toast(partLabel(part) + "已关闭 · 打开支路开关后再开始"); return false; }
        return true;
    }

    void restorePowerFlags() {
        // 优先用 prefs 中上次落盘的 pf_*（由每次配置同步刷新），再回退到 overlay_cfg
        if (prefs != null && prefs.contains("pf_power")) {
            masterPowerOn = prefs.getBoolean("pf_power", true);
            brClicker = prefs.getBoolean("pf_ck", true);
            brMacro = prefs.getBoolean("pf_macro", true);
            brScripts = prefs.getBoolean("pf_scripts", true);
            brUnified = prefs.getBoolean("pf_uni", false);
        } else if (overlayCfg != null) {
            masterPowerOn = overlayCfg.optBoolean("powerOn", true);
            JSONObject b = overlayCfg.optJSONObject("branches");
            if (b != null) {
                brClicker = b.optBoolean("clicker", true); brMacro = b.optBoolean("macro", true);
                brScripts = b.optBoolean("scripts", true); brUnified = b.optBoolean("unified", false);
            }
        }
    }

    void persistPowerFlags() {
        if (prefs != null) {
            prefs.edit().putBoolean("pf_power", masterPowerOn).putBoolean("pf_ck", brClicker)
                    .putBoolean("pf_macro", brMacro).putBoolean("pf_scripts", brScripts)
                    .putBoolean("pf_uni", brUnified).apply();
        }
    }

    // 返回是否有开关状态变化；在 handler 线程调用
    boolean applyPowerFlags(JSONObject o) {
        boolean oldP = masterPowerOn, oldC = brClicker, oldM = brMacro, oldS = brScripts, oldU = brUnified;
        if (o == null || (!o.has("powerOn") && o.optJSONObject("branches") == null)) return false;
        if (o.has("powerOn")) masterPowerOn = o.optBoolean("powerOn", masterPowerOn);
        JSONObject b = o.optJSONObject("branches");
        if (b != null) {
            if (b.has("clicker")) brClicker = b.optBoolean("clicker", true);
            if (b.has("macro")) brMacro = b.optBoolean("macro", true);
            if (b.has("scripts")) brScripts = b.optBoolean("scripts", true);
            if (b.has("unified")) brUnified = b.optBoolean("unified", false);
        }
        persistPowerFlags();
        boolean changed = oldP != masterPowerOn || oldC != brClicker || oldM != brMacro || oldS != brScripts || oldU != brUnified;
        if (!changed) return false;
        boolean stoppedAny = false;
        if (!masterPowerOn) {
            if (ckRunning) { stopClickerInternal(false); stoppedAny = true; }
            if (pbActive) { stopPlaybackInternal(false, false); stoppedAny = true; }
            if (recActive) { stopRecordInternal(true, true); stoppedAny = true; }
        } else {
            if (!brClicker && ckRunning) { stopClickerInternal(false); stoppedAny = true; }
            if (!brMacro) {
                if (recActive) { stopRecordInternal(true, true); stoppedAny = true; }
                if (pbActive && !"scripts".equals(playbackBranchOf(pbCfg))) { stopPlaybackInternal(false, false); stoppedAny = true; }
            }
            if (!brScripts && pbActive && "scripts".equals(playbackBranchOf(pbCfg))) { stopPlaybackInternal(false, false); stoppedAny = true; }
        }
        updatePanelUi(); updateMiniBarUi();
        if (stoppedAny) sendState();
        return true;
    }

    // ======================= 连点 =======================
    public void setClickerConfig(String json) {
        final JSONObject o = parseJson(json);
        if (o == null || handler == null) return;
        handler.post(new Runnable() { @Override public void run() { applyPowerFlags(o); clickerCfg = o; syncMarkersFromCfg(); updatePanelUi(); } });
    }

    public void startClicker(String json) {
        final JSONObject o = parseJson(json);
        if (handler == null) return;
        handler.post(new Runnable() { @Override public void run() { if (o != null) applyPowerFlags(o); startClickerInternal(o != null ? o : clickerCfg); } });
    }

    void startClickerInternal(JSONObject cfg) {
        if (cfg == null) cfg = new JSONObject();
        if (!canNativeStart("clicker", true)) { sendState(); return; }
        clickerCfg = cfg;
        refreshMetrics();
        stopPlaybackInternal(false, true);
        stopClickerInternal(false);
        syncMarkersFromCfg();
        ArrayList<float[]> dodgePts = cfgPointsPx();
        autoDodgeOverlays(dodgePts);
        ckRunning = true; ckPaused = false; ckCount = 0; ckPointIdx = 0; ckCyclesDone = 0; ckElapsed = 0; ckPausedElapsed = 0; ckPausedTotal = 0; ckPausedAt = 0; ckRemaining = 0;
        long delay = Math.max(0, Math.round(cfg.optDouble("delayMs", 0)));
        if (delay > 0) {
            ckDelayPhase = true; ckDelayLeft = delay; ckDelayStart = SystemClock.uptimeMillis();
            ckDelayRunnable = new Runnable() {
                @Override public void run() {
                    if (!ckRunning || ckPaused) return;
                    ckDelayPhase = false; ckStartAt = SystemClock.uptimeMillis(); ckPausedTotal = 0;
                    ckTick();
                }
            };
            handler.postDelayed(ckDelayRunnable, delay);
        } else {
            ckDelayPhase = false; ckStartAt = SystemClock.uptimeMillis(); ckPausedTotal = 0;
            ckTick();
        }
        sendState();
    }

    long currentClickerElapsed() {
        if (!ckRunning) return ckElapsed;
        if (ckDelayPhase) return 0;
        if (ckPaused) return ckPausedElapsed;
        return Math.max(0, SystemClock.uptimeMillis() - ckStartAt - ckPausedTotal);
    }

    double intervalFor(JSONObject cfg, long elapsed) {
        double base = Math.max(1, cfg.optDouble("intervalMs", 100));
        String rhythm = cfg.optString("rhythm", "steady");
        if ("ramp".equals(rhythm)) base *= 1.7 - 0.8 * Math.min(1.0, Math.max(0, elapsed) / 8000.0);
        else if ("wave".equals(rhythm)) base *= 1.0 + 0.35 * Math.sin(Math.max(0, elapsed) * 2 * Math.PI / 2400.0);
        double j = Math.min(95, Math.max(0, cfg.optDouble("jitter", 0))) / 100.0;
        if (j > 0) base *= (1 - j + Math.random() * 2 * j);
        return Math.max(1, base);
    }

    void ckTick() {
        if (!ckRunning || ckPaused || ckDelayPhase) return;
        JSONObject cfg = clickerCfg;
        ArrayList<float[]> pts = new ArrayList<float[]>();
        JSONArray arr = cfg.optJSONArray("points");
        if (arr != null && arr.length() > 0) {
            for (int i = 0; i < arr.length(); i++) {
                JSONObject p = arr.optJSONObject(i);
                if (p != null) pts.add(new float[] { (float) (p.optDouble("x", 0.5) * screenW), (float) (p.optDouble("y", 0.5) * screenH) });
            }
        }
        if (pts.isEmpty()) pts.add(new float[] { (float) (cfg.optDouble("x", 0.5) * screenW), (float) (cfg.optDouble("y", 0.5) * screenH) });
        String mode = cfg.optString("outputMode", "tap");
        long holdMs = Math.max(0, cfg.optLong("holdMs", 0));
        String multi = cfg.optString("multiMode", "sequence");
        ArrayList<float[]> fired = new ArrayList<float[]>();
        int multiCycles = Math.max(0, cfg.optInt("multiCycles", 0));
        if (multiCycles > 0) {
            if ("parallel".equals(multi) && pts.size() > 1) {
                firePoints(pts, mode, holdMs); fired.addAll(pts); ckCount += pts.size(); ckCyclesDone++;
            } else {
                int idx = ckPointIdx % pts.size(); ckPointIdx++;
                ArrayList<float[]> one = new ArrayList<float[]>(); one.add(pts.get(idx));
                firePoints(one, mode, holdMs); fired.add(one.get(0)); ckCount++;
                if (ckPointIdx % pts.size() == 0) ckCyclesDone++;
            }
            for (int i = 0; i < fired.size(); i++) pulseMarker(fired.get(i)[0], fired.get(i)[1]);
            if (ckCyclesDone >= multiCycles) { finishClicker(); return; }
        } else {
            if ("parallel".equals(multi) && pts.size() > 1) {
                firePoints(pts, mode, holdMs); fired.addAll(pts); ckCount += pts.size();
            } else {
                int idx = ckPointIdx % pts.size(); ckPointIdx++;
                ArrayList<float[]> one = new ArrayList<float[]>(); one.add(pts.get(idx));
                firePoints(one, mode, holdMs); fired.add(one.get(0)); ckCount++;
            }
            for (int i = 0; i < fired.size(); i++) pulseMarker(fired.get(i)[0], fired.get(i)[1]);
            int repeat = cfg.optInt("repeat", 0);
            if (repeat > 0 && ckCount >= repeat) { finishClicker(); return; }
        }
        long elapsed = currentClickerElapsed();
        long wait = Math.max(1, Math.round(intervalFor(cfg, elapsed)));
        ckNextAt = SystemClock.uptimeMillis() + wait;
        handler.postDelayed(ckRunnable, wait);
        long now = SystemClock.uptimeMillis();
        if (now - ckLastEmit >= 180) { ckLastEmit = now; ckElapsed = elapsed; emitStateOnly(); }
    }

    void firePoints(ArrayList<float[]> pts, String mode, long holdMs) {
        if ("hold".equals(mode)) multiStroke(pts, Math.max(40, holdMs));
        else if ("double".equals(mode)) {
            multiStroke(pts, 30);
            final ArrayList<float[]> copy = new ArrayList<float[]>(pts);
            handler.postDelayed(new Runnable() { @Override public void run() { if (ckRunning && !ckPaused) multiStroke(copy, 30); } }, 70);
        } else multiStroke(pts, 30);
    }

    void finishClicker() {
        ckElapsed = currentClickerElapsed();
        ckRunning = false; ckPaused = false; ckDelayPhase = false;
        handler.removeCallbacks(ckRunnable);
        if (ckDelayRunnable != null) handler.removeCallbacks(ckDelayRunnable);
        sendState();
        toast("连点完成 · 共 " + ckCount + " 次");
    }

    public void pauseClicker() {
        if (handler == null) return;
        handler.post(new Runnable() { @Override public void run() { pauseClickerInternal(); } });
    }

    void pauseClickerInternal() {
        if (!ckRunning || ckPaused) return;
        long now = SystemClock.uptimeMillis();
        if (ckDelayPhase) {
            if (ckDelayRunnable != null) handler.removeCallbacks(ckDelayRunnable);
            ckDelayLeft = Math.max(0, ckDelayLeft - (now - ckDelayStart));
        } else {
            ckPausedElapsed = Math.max(0, now - ckStartAt - ckPausedTotal);
            ckPausedAt = now; ckRemaining = Math.max(0, ckNextAt - now);
            handler.removeCallbacks(ckRunnable);
        }
        ckPaused = true; ckElapsed = ckPausedElapsed; sendState();
    }

    public void resumeClicker() {
        if (handler == null) return;
        handler.post(new Runnable() { @Override public void run() { resumeClickerInternal(); } });
    }

    void resumeClickerInternal() {
        if (!ckRunning || !ckPaused) return;
        if (!canNativeStart("clicker", true)) { sendState(); return; }
        ckPaused = false;
        if (ckDelayPhase) {
            ckDelayStart = SystemClock.uptimeMillis();
            handler.postDelayed(ckDelayRunnable, Math.max(0, ckDelayLeft));
        } else {
            ckPausedTotal += SystemClock.uptimeMillis() - ckPausedAt;
            handler.postDelayed(ckRunnable, Math.max(0, ckRemaining));
        }
        sendState();
    }

    public void stopClicker() {
        if (handler == null) return;
        handler.post(new Runnable() { @Override public void run() { stopClickerInternal(true); } });
    }

    void stopClickerInternal(boolean notify) {
        boolean was = ckRunning;
        if (was) ckElapsed = currentClickerElapsed();
        ckRunning = false; ckPaused = false; ckDelayPhase = false;
        if (handler != null) {
            handler.removeCallbacks(ckRunnable);
            if (ckDelayRunnable != null) handler.removeCallbacks(ckDelayRunnable);
        }
        if (was || notify) { if (notify) sendState(); else updatePanelUi(); }
    }

    // ======================= 回放（断点续接 + 回到录制应用 + 不误点小窗） =======================
    public void setPlaybackScript(String json) {
        final JSONObject o = parseJson(json);
        if (o == null || handler == null) return;
        handler.post(new Runnable() { @Override public void run() { applyPowerFlags(o); pbCfg = o; updatePanelUi(); } });
    }

    public void startPlayback(String json) {
        final JSONObject o = parseJson(json);
        if (handler == null) return;
        handler.post(new Runnable() { @Override public void run() { if (o != null) applyPowerFlags(o); startPlaybackInternal(o != null ? o : pbCfg); } });
    }

    public void continuePlayback() {
        if (handler == null) return;
        handler.post(new Runnable() { @Override public void run() { continuePlaybackInternal(); } });
    }

    void continuePlaybackInternal() {
        if (pbActive && pbPaused) { resumePlaybackInternal(); return; }
        if (pbActive && !pbPaused) return;
        JSONObject cp = pbCheckpoint;
        if (cp == null && prefs != null) cp = parseJson(prefs.getString("pb_checkpoint", ""));
        if (cp != null) {
            JSONObject cfg = parseJson(cp.optString("cfg", ""));
            if (cfg != null && cfg.optJSONArray("events") != null && cfg.optJSONArray("events").length() > 0) {
                if (!canNativeStart(playbackBranchOf(cfg), true)) return;
                int idx = cp.optInt("idx", 0), loop = cp.optInt("loop", 0);
                try { cfg.put("startIndex", idx); cfg.put("startLoop", loop); } catch (Exception e) {}
                pbCheckpoint = cp;
                startPlaybackInternal(cfg);
                toast("从断点第 " + (idx + 1) + " 条接着回放");
                return;
            }
        }
        if (pbCfg != null && pbCfg.optJSONArray("events") != null && pbCfg.optJSONArray("events").length() > 0) {
            if (!canNativeStart(playbackBranchOf(pbCfg), true)) return;
            startPlaybackInternal(pbCfg);
            toast("暂无可接断点，已从头回放");
        } else toast("还没有可回放的脚本");
    }

    void startPlaybackInternal(JSONObject cfg) {
        startPlaybackInternal(cfg, -1);
    }

    void startPlaybackInternal(JSONObject cfg, int forceStartIndex) {
        if (cfg == null) return;
        if (!canNativeStart(playbackBranchOf(cfg), true)) { sendState(); return; }
        JSONArray events = cfg.optJSONArray("events");
        if (events == null || events.length() == 0) { toast("还没有可回放的脚本"); return; }
        suppressNextCpSave = true;
        stopClickerInternal(false);
        stopPlaybackInternal(false, true);
        suppressNextCpSave = false;
        refreshMetrics();
        pbCfg = cfg;
        pbEvents = events; pbTotal = events.length();
        pbSpeed = Math.max(0.1, Math.min(20.0, cfg.optDouble("speed", 1)));
        pbLoops = Math.max(1, cfg.optInt("loops", 1));
        pbForever = cfg.optBoolean("loopForever", false);
        pbGap = Math.max(0, cfg.optLong("gapMs", 0));
        boolean trim = cfg.optBoolean("trimStart", false);
        JSONObject first = events.optJSONObject(0);
        long firstAt = first != null ? first.optLong("at", 0) : 0;
        pbOffset = (trim && firstAt > 0) ? firstAt : 0;
        pbName = cfg.optString("name", "");
        pbActive = true; pbPaused = false;
        autoDodgeOverlays(playbackSamplePoints());
        final int sIdx = forceStartIndex >= 0 ? forceStartIndex : Math.max(0, Math.min(cfg.optInt("startIndex", 0), events.length() - 1));
        final int sLoop = Math.max(0, cfg.optInt("startLoop", 0));

        // 目标 App：若配置了回放前切回录制应用，且当前不在目标 App，先切过去再开跑
        String targetPkg = cfg.optString("targetApp", "");
        boolean wantSwitch = cfg.optBoolean("returnToApp", false) && targetPkg != null && targetPkg.length() > 0 && !targetPkg.equals(getPackageName());
        String curFg = foregroundApp();
        if (wantSwitch && !targetPkg.equals(curFg)) {
            final String pk = targetPkg;
            boolean switched = bringAppToFront(pk);
            if (switched) {
                pbStatusExtra = "正在切到录制应用…";
                sendState();
                Runnable go = new Runnable() { @Override public void run() {
                    if (!pbActive || pbPaused) return;
                    pbStatusExtra = "";
                    startLoopFrom(sLoop, sIdx);
                } };
                pbRunnables.add(go);
                handler.postDelayed(go, Math.max(350, cfg.optLong("switchDelayMs", 850)));
                return;
            }
        }
        pbStatusExtra = "";
        startLoopFrom(sLoop, sIdx);
        sendState();
    }

    boolean suppressNextCpSave = false;
    String pbStatusExtra = "";

    boolean bringAppToFront(String pkg) {
        if (pkg == null || pkg.length() == 0) return false;
        try {
            ActivityManager am = (ActivityManager) getSystemService(ACTIVITY_SERVICE);
            if (am != null) {
                List<ActivityManager.RunningTaskInfo> tasks = am.getRunningTasks(30);
                if (tasks != null) {
                    for (ActivityManager.RunningTaskInfo t : tasks) {
                        if (t.baseActivity != null && pkg.equals(t.baseActivity.getPackageName())) {
                            try { am.moveTaskToFront(t.id, 0); return true; } catch (Exception ignored) {}
                        }
                    }
                }
            }
        } catch (Exception ignored) {}
        try {
            Intent it = getPackageManager().getLaunchIntentForPackage(pkg);
            if (it != null) {
                it.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_REORDER_TO_FRONT);
                startActivity(it);
                return true;
            }
        } catch (Exception e) {}
        return false;
    }

    long scriptDuration(JSONArray events) {
        long end = 0;
        for (int i = 0; i < events.length(); i++) {
            JSONObject e = events.optJSONObject(i);
            if (e == null) continue;
            long at = e.optLong("at", 0);
            String type = e.optString("type", "tap");
            long d = 0;
            if ("swipe".equals(type)) d = e.optLong("dur", 0);
            else if ("wait".equals(type)) d = e.optLong("ms", 0);
            else d = e.optLong("hold", 0);
            end = Math.max(end, at + d);
        }
        return end;
    }

    void startLoop(int loop) { startLoopFrom(loop, 0); }

    void startLoopFrom(int loop, int fromIdx) {
        pbLoop = loop; pbIdx = Math.max(0, fromIdx); pbElapsed = 0;
        long base = pbOffset;
        if (fromIdx > 0 && fromIdx < pbEvents.length()) {
            JSONObject e0 = pbEvents.optJSONObject(fromIdx);
            if (e0 != null) base = e0.optLong("at", 0);
        }
        pbBaseAt = base;
        pbLoopDur = Math.max(0, scriptDuration(pbEvents) - pbBaseAt);
        pbLoopStartWall = SystemClock.uptimeMillis();
        scheduleFromLoop(0, fromIdx);
        sendState();
    }

    void scheduleFromLoop(long elapsed, int minIdx) {
        clearPbRunnables();
        for (int i = 0; i < pbEvents.length(); i++) {
            final JSONObject ev = pbEvents.optJSONObject(i);
            if (ev == null) continue;
            if (i < minIdx) continue;
            final int idx = i;
            long due = Math.round((ev.optLong("at", 0) - pbBaseAt) / pbSpeed);
            if (due < elapsed - 1) continue;
            long delay = Math.max(0, due - elapsed);
            Runnable r = new Runnable() {
                @Override public void run() {
                    if (!pbActive || pbPaused) return;
                    pbIdx = idx + 1;
                    fireEvent(ev);
                    long now = SystemClock.uptimeMillis();
                    if (now - pbLastEmit >= 180) { pbLastEmit = now; emitStateOnly(); }
                }
            };
            pbRunnables.add(r);
            handler.postDelayed(r, delay);
        }
        long endDue = Math.round(pbLoopDur / pbSpeed);
        long endDelay = Math.max(0, endDue - elapsed);
        Runnable endR = new Runnable() { @Override public void run() { finishLoop(); } };
        pbRunnables.add(endR);
        handler.postDelayed(endR, endDelay);
    }

    void fireEvent(JSONObject ev) {
        String type = ev.optString("type", "tap");
        if ("tap".equals(type)) {
            float x = (float) (ev.optDouble("x", 0.5) * screenW);
            float y = (float) (ev.optDouble("y", 0.5) * screenH);
            long hold = ev.optLong("hold", 0);
            if (hold > 0) tap(x, y, Math.max(40, Math.round(hold / pbSpeed)));
            else tap(x, y, 30);
        } else if ("swipe".equals(type)) {
            float x1 = (float) (ev.optDouble("x1", 0) * screenW);
            float y1 = (float) (ev.optDouble("y1", 0) * screenH);
            float x2 = (float) (ev.optDouble("x2", 1) * screenW);
            float y2 = (float) (ev.optDouble("y2", 0) * screenH);
            long dur = Math.max(20, Math.round(ev.optLong("dur", 300) / pbSpeed));
            swipe(x1, y1, x2, y2, dur);
        }
    }

    void finishLoop() {
        if (!pbActive) return;
        boolean more = pbForever || pbLoop + 1 < pbLoops;
        if (!more) { finishPlayback(); return; }
        final int next = pbLoop + 1;
        clearPbRunnables();
        Runnable r = new Runnable() { @Override public void run() { if (pbActive && !pbPaused) startLoop(next); } };
        pbRunnables.add(r);
        handler.postDelayed(r, pbGap);
    }

    void saveCheckpoint(boolean force) {
        if (pbEvents == null || pbEvents.length() == 0) return;
        int idx = pbIdx;
        if (!force && (idx <= 0 || idx >= pbEvents.length())) return;
        if (idx <= 0 || idx >= pbEvents.length()) {
            pbCheckpoint = null;
            if (prefs != null) prefs.edit().remove("pb_checkpoint").apply();
            return;
        }
        try {
            JSONObject o = new JSONObject();
            o.put("name", pbName); o.put("idx", idx); o.put("loop", pbLoop); o.put("ts", System.currentTimeMillis());
            o.put("total", pbTotal); o.put("cfg", pbCfg != null ? pbCfg.toString() : "");
            pbCheckpoint = o;
            if (prefs != null) prefs.edit().putString("pb_checkpoint", o.toString()).apply();
        } catch (Exception e) {}
    }

    void finishPlayback() {
        pbActive = false; pbPaused = false; pbStatusExtra = "";
        clearPbRunnables();
        pbCheckpoint = null;
        if (prefs != null) prefs.edit().remove("pb_checkpoint").apply();
        sendState();
        toast("回放完成");
    }

    public void pausePlayback() {
        if (handler == null) return;
        handler.post(new Runnable() { @Override public void run() { pausePlaybackInternal(); } });
    }

    void pausePlaybackInternal() {
        if (!pbActive || pbPaused) return;
        long elapsed = Math.min(Math.round(pbLoopDur / pbSpeed), SystemClock.uptimeMillis() - pbLoopStartWall);
        pbElapsed = Math.max(0, elapsed);
        pbPaused = true;
        clearPbRunnables();
        saveCheckpoint(false);
        sendState();
    }

    public void resumePlayback() {
        if (handler == null) return;
        handler.post(new Runnable() { @Override public void run() { resumePlaybackInternal(); } });
    }

    void resumePlaybackInternal() {
        if (!pbActive || !pbPaused) return;
        if (!canNativeStart(playbackBranchOf(pbCfg), true)) { sendState(); return; }
        pbPaused = false;
        pbLoopStartWall = SystemClock.uptimeMillis() - pbElapsed;
        scheduleFromLoop(pbElapsed, pbIdx);
        sendState();
    }

    public void stopPlayback() {
        if (handler == null) return;
        handler.post(new Runnable() { @Override public void run() { stopPlaybackInternal(true); } });
    }

    void stopPlaybackInternal(boolean notify) { stopPlaybackInternal(notify, false); }

    void stopPlaybackInternal(boolean notify, boolean suppressCp) {
        boolean was = pbActive;
        if (was && !suppressCp && !suppressNextCpSave) saveCheckpoint(true);
        pbActive = false; pbPaused = false; pbStatusExtra = "";
        clearPbRunnables();
        if (was || notify) { if (notify) sendState(); else updatePanelUi(); }
    }

    void clearPbRunnables() {
        if (handler == null) return;
        for (int i = 0; i < pbRunnables.size(); i++) handler.removeCallbacks(pbRunnables.get(i));
        pbRunnables.clear();
    }

    // ======================= 全屏录制悬浮层 =======================
    public void startRecord() {
        if (handler == null) return;
        handler.post(new Runnable() { @Override public void run() { startRecordInternal(); } });
    }

    void startRecordInternal() {
        if (recActive) return;
        if (!canNativeStart("macro", true)) return;
        stopClickerInternal(false);
        suppressNextCpSave = true; stopPlaybackInternal(false, true); suppressNextCpSave = false;
        removeView(pickerView); pickerView = null;
        removeView(scriptListView); scriptListView = null;
        refreshMetrics();
        // 录制时悬浮层盖在目标 App 上，foregroundApp 取到的正是底下的目标应用包名
        String fg = foregroundApp();
        recAppPkg = (fg != null && !fg.equals(getPackageName())) ? fg : "";
        recActive = true; recCount = 0; recEvents = new JSONArray(); recStartAt = SystemClock.uptimeMillis(); recHasDown = false; recMoved = false;
        FrameLayout root = new FrameLayout(this);
        GradientDrawable bg = new GradientDrawable(); bg.setColor(Color.parseColor("#55101214")); root.setBackground(bg);
        LinearLayout bar = new LinearLayout(this);
        bar.setOrientation(LinearLayout.HORIZONTAL); bar.setGravity(Gravity.CENTER_VERTICAL);
        GradientDrawable bbg = new GradientDrawable(); bbg.setColor(Color.parseColor("#F224272A")); bbg.setCornerRadius(dp(12)); bbg.setStroke(dp(1), C_LINE);
        bar.setBackground(bbg); bar.setPadding(dp(10), dp(6), dp(6), dp(6));
        recStatus = new TextView(this);
        recStatus.setTextColor(C_TEXT); recStatus.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12f);
        recStatus.setText("● 录制中 · 0 条");
        bar.addView(recStatus, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        TextView cancelBtn = makeBtn("取消", C_CARD2, C_TEXT, 0);
        TextView saveBtn = makeBtn("停止保存", C_DANGER, C_ON_DANGER, 0);
        LinearLayout.LayoutParams cbLp = new LinearLayout.LayoutParams(dp(54), ViewGroup.LayoutParams.WRAP_CONTENT); cbLp.setMargins(dp(3), 0, dp(3), 0);
        bar.addView(cancelBtn, cbLp); bar.addView(saveBtn, new LinearLayout.LayoutParams(dp(78), ViewGroup.LayoutParams.WRAP_CONTENT));
        FrameLayout.LayoutParams barLp = new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        barLp.setMargins(dp(10), dp(32), dp(10), 0); barLp.gravity = Gravity.TOP;
        root.addView(bar, barLp);
        TextView hint = new TextView(this);
        hint.setText("在屏幕上正常操作（被录制层拦截），录完点上方「停止保存」\n" + (recAppPkg.length() > 0 ? ("回放将自动回到：" + recAppPkg) : "停止保存后回到 huXuh 命名并回放"));
        hint.setTextColor(C_TEXT2); hint.setTextSize(TypedValue.COMPLEX_UNIT_SP, 11.5f); hint.setGravity(Gravity.CENTER);
        hint.setBackgroundColor(Color.parseColor("#B3141618")); hint.setPadding(dp(10), dp(6), dp(10), dp(6));
        FrameLayout.LayoutParams hintLp = new FrameLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        hintLp.gravity = Gravity.BOTTOM | Gravity.CENTER_HORIZONTAL; hintLp.setMargins(dp(12), 0, dp(12), dp(36));
        root.addView(hint, hintLp);
        root.setClickable(true);
        root.setOnTouchListener(new View.OnTouchListener() {
            @Override public boolean onTouch(View v, MotionEvent e) {
                if (!recActive) return false;
                switch (e.getActionMasked()) {
                    case MotionEvent.ACTION_DOWN:
                        recDownX = e.getRawX(); recDownY = e.getRawY();
                        recDownT = SystemClock.uptimeMillis() - recStartAt;
                        recMoved = false; recHasDown = true;
                        return true;
                    case MotionEvent.ACTION_MOVE:
                        if (recHasDown && Math.hypot(e.getRawX() - recDownX, e.getRawY() - recDownY) > dp(10)) recMoved = true;
                        return true;
                    case MotionEvent.ACTION_UP:
                        if (!recHasDown) return true;
                        recHasDown = false;
                        long now = SystemClock.uptimeMillis() - recStartAt;
                        long dur = Math.max(0, now - recDownT);
                        float ux = e.getRawX(), uy = e.getRawY();
                        try {
                            JSONObject ev = new JSONObject();
                            if (recMoved || Math.hypot(ux - recDownX, uy - recDownY) > dp(10)) {
                                ev.put("type", "swipe"); ev.put("at", recDownT);
                                ev.put("x1", round4(recDownX / screenW)); ev.put("y1", round4(recDownY / screenH));
                                ev.put("x2", round4(ux / screenW)); ev.put("y2", round4(uy / screenH));
                                ev.put("dur", Math.max(20, dur));
                            } else {
                                ev.put("type", "tap"); ev.put("at", recDownT);
                                ev.put("x", round4(recDownX / screenW)); ev.put("y", round4(recDownY / screenH));
                                if (dur >= 400) ev.put("hold", dur);
                            }
                            recEvents.put(ev);
                            recCount = recEvents.length();
                            if (recStatus != null) recStatus.setText("● 录制中 · " + recCount + " 条");
                        } catch (Exception ex) {}
                        return true;
                    case MotionEvent.ACTION_CANCEL:
                        recHasDown = false; return true;
                }
                return true;
            }
        });
        cancelBtn.setOnClickListener(new View.OnClickListener() { @Override public void onClick(View v) { stopRecord(false); } });
        saveBtn.setOnClickListener(new View.OnClickListener() { @Override public void onClick(View v) { stopRecord(true); } });
        recordView = root;
        try { wm.addView(root, lpFull()); } catch (Exception e) { recordView = null; recActive = false; return; }
        sendState();
    }

    public void stopRecord(final boolean save) {
        if (handler == null) { return; }
        handler.post(new Runnable() { @Override public void run() { stopRecordInternal(save, false); } });
    }

    public void stopRecordSilent(final boolean save) {
        if (handler == null) { return; }
        handler.post(new Runnable() { @Override public void run() { stopRecordInternal(save, true); } });
    }

    void stopRecordInternal(boolean save) { stopRecordInternal(save, false); }

    void stopRecordInternal(boolean save, boolean silent) {
        if (!recActive && recordView == null) { if (!save && !silent) MainActivity.postEvent("recordCancel", new JSONObject()); return; }
        recActive = false; recHasDown = false;
        removeView(recordView); recordView = null; recStatus = null;
        if (save && recEvents.length() > 0) {
            try {
                JSONObject o = new JSONObject();
                o.put("events", recEvents); o.put("duration", scriptDuration(recEvents)); o.put("app", recAppPkg);
                if (silent) o.put("silent", true);
                MainActivity.postEvent("recorded", o);
                if (!silent) bringMainFront();
            } catch (Exception e) {}
        } else {
            if (silent) {
                try { JSONObject c = new JSONObject(); c.put("silent", true); MainActivity.postEvent("recordCancel", c); } catch (Exception e) {}
            } else {
                MainActivity.postEvent("recordCancel", new JSONObject());
                if (save) toast("这次没有抓到动作，未保存");
            }
        }
        recEvents = new JSONArray();
        sendState();
    }

    // ======================= 全屏取点（圆圈+序号即点即显、可拖圆/调序/删除、试按有响应、顶部确认保存） =======================
    public void pickPoint() { pickPoint("{}"); }

    public void pickPoint(final String json) {
        if (handler == null) return;
        final JSONObject o = parseJson(json);
        handler.post(new Runnable() { @Override public void run() { showPickerInternal(o); } });
    }

    void showPickerInternal(JSONObject opt) {
        removeView(pickerView); pickerView = null;
        removeView(scriptListView); scriptListView = null;
        refreshMetrics();
        if (panelOpen) { panelOpen = false; updatePanelUi(); }
        removeView(panelView); panelView = null;
        final ArrayList<float[]> cands = new ArrayList<float[]>();
        final ArrayList<float[]> pulses = new ArrayList<float[]>();
        JSONArray initPts = opt != null ? opt.optJSONArray("points") : null;
        if (initPts != null) {
            for (int i = 0; i < initPts.length(); i++) {
                JSONObject p = initPts.optJSONObject(i);
                if (p != null) cands.add(new float[] { (float) (p.optDouble("x", 0.5) * screenW), (float) (p.optDouble("y", 0.5) * screenH) });
            }
        } else if (clickerCfg != null) {
            JSONArray arr = clickerCfg.optJSONArray("points");
            if (arr != null) { for (int i = 0; i < arr.length(); i++) { JSONObject p = arr.optJSONObject(i); if (p != null) cands.add(new float[] { (float) (p.optDouble("x", 0.5) * screenW), (float) (p.optDouble("y", 0.5) * screenH) }); } }
            if (cands.isEmpty() && clickerCfg.has("x")) cands.add(new float[] { (float) (clickerCfg.optDouble("x", 0.5) * screenW), (float) (clickerCfg.optDouble("y", 0.5) * screenH) });
        }
        final String[] modeRef = new String[] { opt != null && opt.has("multiMode") ? opt.optString("multiMode", "sequence") : clickerCfg.optString("multiMode", "sequence") };
        final boolean[] showMarks = new boolean[] { opt == null || opt.optBoolean("showMarks", true) };
        final int[] selIdx = new int[] { -1 };
        final int[] touchIdx = new int[] { -1 };
        final boolean[] draggingCross = new boolean[] { false };
        final float[] crossXY = new float[] { screenW / 2f, screenH / 2f };

        final FrameLayout root = new FrameLayout(this);
        GradientDrawable bg = new GradientDrawable(); bg.setColor(Color.parseColor("#4A101214")); root.setBackground(bg);

        final View canvasView = new View(this) {
            void drawCoordTag(Canvas canvas, float cx, float cy, String label) {
                Paint tp = new Paint(Paint.ANTI_ALIAS_FLAG); tp.setTextSize(dp(11)); tp.setFakeBoldText(true);
                float tw = tp.measureText(label) + dp(12);
                float lx = cx + dp(18), ly = cy - dp(14);
                if (lx + tw > screenW - dp(8)) lx = cx - dp(18) - tw;
                if (ly < dp(120)) ly = cy + dp(26);
                Paint bgp = new Paint(Paint.ANTI_ALIAS_FLAG); bgp.setColor(Color.parseColor("#EE1B1E20"));
                canvas.drawRoundRect(new RectF(lx, ly, lx + tw, ly + dp(22)), dp(6), dp(6), bgp);
                tp.setColor(C_TEXT);
                Paint.FontMetrics fm = tp.getFontMetrics();
                canvas.drawText(label, lx + dp(6), ly + dp(11) - (fm.ascent + fm.descent) / 2f, tp);
            }
            @Override protected void onDraw(Canvas canvas) {
                super.onDraw(canvas);
                int n = cands.size();
                if ("sequence".equals(modeRef[0]) && n > 1 && showMarks[0]) {
                    Paint ln = new Paint(Paint.ANTI_ALIAS_FLAG); ln.setColor(Color.parseColor("#99B8E356")); ln.setStrokeWidth(dp(2)); ln.setStyle(Paint.Style.STROKE);
                    Path p = new Path(); p.moveTo(cands.get(0)[0], cands.get(0)[1]);
                    for (int i = 1; i < n; i++) p.lineTo(cands.get(i)[0], cands.get(i)[1]);
                    canvas.drawPath(p, ln);
                }
                Paint fill = new Paint(Paint.ANTI_ALIAS_FLAG); fill.setColor(C_ACCENT); fill.setStyle(Paint.Style.FILL);
                Paint ring = new Paint(Paint.ANTI_ALIAS_FLAG); ring.setColor(Color.parseColor("#F2141618")); ring.setStyle(Paint.Style.STROKE); ring.setStrokeWidth(dp(2.5f));
                Paint selR = new Paint(Paint.ANTI_ALIAS_FLAG); selR.setColor(C_TEXT); selR.setStyle(Paint.Style.STROKE); selR.setStrokeWidth(dp(2.5f));
                Paint txt = new Paint(Paint.ANTI_ALIAS_FLAG); txt.setColor(C_ON_ACCENT); txt.setTextAlign(Paint.Align.CENTER); txt.setTextSize(dp(13)); txt.setFakeBoldText(true);
                Paint.FontMetrics fm = txt.getFontMetrics();
                for (int i = 0; i < n; i++) {
                    float cx = cands.get(i)[0], cy = cands.get(i)[1];
                    boolean sel = (selIdx[0] == i);
                    canvas.drawCircle(cx, cy, dp(16), ring);
                    canvas.drawCircle(cx, cy, dp(14.5f), fill);
                    canvas.drawText(String.valueOf(i + 1), cx, cy - (fm.ascent + fm.descent) / 2f, txt);
                    if (sel) { canvas.drawCircle(cx, cy, dp(21), selR); drawCoordTag(canvas, cx, cy, "第 " + (i + 1) + " 点  X " + Math.round(cx / screenW * 100) + "% · Y " + Math.round(cy / screenH * 100) + "%"); }
                }
                if (draggingCross[0]) {
                    float cx = crossXY[0], cy = crossXY[1];
                    Paint p = new Paint(Paint.ANTI_ALIAS_FLAG); p.setColor(C_ACCENT); p.setStyle(Paint.Style.STROKE); p.setStrokeWidth(dp(2));
                    canvas.drawCircle(cx, cy, dp(22), p);
                    canvas.drawLine(cx - dp(38), cy, cx - dp(10), cy, p); canvas.drawLine(cx + dp(10), cy, cx + dp(38), cy, p);
                    canvas.drawLine(cx, cy - dp(38), cx, cy - dp(10), p); canvas.drawLine(cx, cy + dp(10), cx, cy + dp(38), p);
                    drawCoordTag(canvas, cx, cy, "落点 X " + Math.round(cx / screenW * 100) + "% · Y " + Math.round(cy / screenH * 100) + "%");
                }
                long now = SystemClock.uptimeMillis();
                Paint pl = new Paint(Paint.ANTI_ALIAS_FLAG); pl.setStyle(Paint.Style.STROKE); pl.setStrokeWidth(dp(2.5f));
                for (int i = pulses.size() - 1; i >= 0; i--) {
                    float[] p = pulses.get(i); float age = (now - p[2]) / 320f;
                    if (age >= 1f) { pulses.remove(i); continue; }
                    pl.setColor(Color.argb(Math.round(240 * (1f - age)), 184, 227, 86));
                    canvas.drawCircle(p[0], p[1], dp(14 + age * 34), pl);
                }
                if (!pulses.isEmpty()) postInvalidateDelayed(32);
            }
        };
        root.addView(canvasView, new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT));

        // 顶部操作条（两行，紧凑、可点）
        LinearLayout topCard = new LinearLayout(this);
        topCard.setOrientation(LinearLayout.VERTICAL); topCard.setClickable(true);
        GradientDrawable tbg = new GradientDrawable(); tbg.setColor(Color.parseColor("#F224272A")); tbg.setCornerRadius(dp(12)); tbg.setStroke(dp(1), C_LINE);
        topCard.setBackground(tbg); topCard.setPadding(dp(10), dp(8), dp(10), dp(8));
        LinearLayout tr1 = row();
        final TextView tip = new TextView(this);
        tip.setText("点空白处加圈 · 点圆圈选中"); tip.setTextColor(C_TEXT); tip.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12f); tip.setTypeface(Typeface.DEFAULT_BOLD); tip.setSingleLine(true);
        tr1.addView(tip, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        TextView cancelBtn = makeBtn("取消", C_CARD2, C_TEXT, 0);
        TextView okBtn = makeBtn("确认", C_ACCENT, C_ON_ACCENT, 0);
        cancelBtn.setMinHeight(dp(34)); okBtn.setMinHeight(dp(34));
        LinearLayout.LayoutParams cbLp = new LinearLayout.LayoutParams(dp(54), ViewGroup.LayoutParams.WRAP_CONTENT); cbLp.setMargins(dp(4), 0, dp(4), 0);
        tr1.addView(cancelBtn, cbLp); tr1.addView(okBtn, new LinearLayout.LayoutParams(dp(62), ViewGroup.LayoutParams.WRAP_CONTENT));
        topCard.addView(tr1);
        LinearLayout tr2 = row();
        final TextView modeBtn = makeBtn("先后 1→2", C_CARD2, C_ACCENT, 0); modeBtn.setMinHeight(dp(32));
        final TextView undoBtn = makeBtn("撤销", C_CARD2, C_TEXT, 0); undoBtn.setMinHeight(dp(32));
        final TextView clrBtn = makeBtn("清空", C_CARD2, C_TEXT, 0); clrBtn.setMinHeight(dp(32));
        final TextView testBtn = makeBtn("试按", C_CARD2, C_ACCENT, 0); testBtn.setMinHeight(dp(32));
        modeBtn.setText(modeRef[0].equals("sequence") ? "先后 1→2" : "同时点");
        tr2.addView(modeBtn, rowLp(1)); tr2.addView(undoBtn, rowLp(1)); tr2.addView(clrBtn, rowLp(1)); tr2.addView(testBtn, rowLp(1));
        topCard.addView(tr2);
        FrameLayout.LayoutParams tLp = new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        tLp.setMargins(dp(8), dp(30), dp(8), 0); tLp.gravity = Gravity.TOP;
        root.addView(topCard, tLp);

        // 选中圆圈底部调序/删除浮条
        final LinearLayout selBar = new LinearLayout(this);
        selBar.setOrientation(LinearLayout.HORIZONTAL); selBar.setGravity(Gravity.CENTER_VERTICAL); selBar.setClickable(true); selBar.setVisibility(View.GONE);
        GradientDrawable sbg = new GradientDrawable(); sbg.setColor(Color.parseColor("#F224272A")); sbg.setCornerRadius(dp(10)); sbg.setStroke(dp(1), C_ACCENT);
        selBar.setBackground(sbg); selBar.setPadding(dp(10), dp(6), dp(6), dp(6));
        final TextView selInfo = new TextView(this); selInfo.setTextColor(C_TEXT); selInfo.setTextSize(TypedValue.COMPLEX_UNIT_SP, 11.5f); selInfo.setSingleLine(true);
        selBar.addView(selInfo, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        TextView upBtn = makeBtn("前移", C_CARD2, C_TEXT, 0); TextView dnBtn = makeBtn("后移", C_CARD2, C_TEXT, 0); TextView delBtn = makeBtn("删除", C_DANGER, C_ON_DANGER, 0);
        LinearLayout.LayoutParams sbp = new LinearLayout.LayoutParams(dp(48), ViewGroup.LayoutParams.WRAP_CONTENT); sbp.setMargins(dp(2), 0, dp(2), 0);
        LinearLayout.LayoutParams sbp2 = new LinearLayout.LayoutParams(dp(48), ViewGroup.LayoutParams.WRAP_CONTENT); sbp2.setMargins(dp(2), 0, dp(2), 0);
        LinearLayout.LayoutParams sbp3 = new LinearLayout.LayoutParams(dp(52), ViewGroup.LayoutParams.WRAP_CONTENT); sbp3.setMargins(dp(2), 0, 0, 0);
        selBar.addView(upBtn, sbp); selBar.addView(dnBtn, sbp2); selBar.addView(delBtn, sbp3);
        FrameLayout.LayoutParams sLp = new FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        sLp.setMargins(dp(10), 0, dp(10), dp(72)); sLp.gravity = Gravity.BOTTOM;
        root.addView(selBar, sLp);

        TextView hint = new TextView(this);
        hint.setText("拖动圆圈微调位置 · 点「试按」让下方应用真实响应一次");
        hint.setTextColor(C_TEXT2); hint.setTextSize(TypedValue.COMPLEX_UNIT_SP, 11f); hint.setGravity(Gravity.CENTER);
        hint.setBackgroundColor(Color.parseColor("#C2141618")); hint.setPadding(dp(8), dp(4), dp(8), dp(4));
        FrameLayout.LayoutParams hLp = new FrameLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        hLp.gravity = Gravity.BOTTOM | Gravity.CENTER_HORIZONTAL; hLp.setMargins(0, 0, 0, dp(28));
        root.addView(hint, hLp);

        final Runnable refreshSelUi = new Runnable() { @Override public void run() {
            int s = selIdx[0];
            if (s >= 0 && s < cands.size()) {
                float[] p = cands.get(s);
                selInfo.setText("第 " + (s + 1) + "/" + cands.size() + " 点  " + Math.round(p[0] / screenW * 100) + "%, " + Math.round(p[1] / screenH * 100) + "%");
                selBar.setVisibility(View.VISIBLE);
            } else selBar.setVisibility(View.GONE);
            tip.setText("已选 " + cands.size() + " 点 · 点屏幕加圈");
            modeBtn.setText(modeRef[0].equals("sequence") ? "先后 1→2" : "同时点");
            canvasView.invalidate();
        } };
        refreshSelUi.run();

        root.setClickable(true);
        root.setOnTouchListener(new View.OnTouchListener() {
            float downX = 0, downY = 0; boolean movedCircle = false;
            @Override public boolean onTouch(View v, MotionEvent e) {
                float rx = e.getRawX(), ry = e.getRawY();
                switch (e.getActionMasked()) {
                    case MotionEvent.ACTION_DOWN: {
                        int hit = -1; float best = dp(25);
                        for (int i = 0; i < cands.size(); i++) { float[] p = cands.get(i); float d = (float) Math.hypot(p[0] - rx, p[1] - ry); if (d < best) { best = d; hit = i; } }
                        downX = rx; downY = ry; movedCircle = false;
                        if (hit >= 0) { touchIdx[0] = hit; selIdx[0] = hit; draggingCross[0] = false; } 
                        else { touchIdx[0] = -1; selIdx[0] = -1; draggingCross[0] = true; crossXY[0] = rx; crossXY[1] = ry; }
                        refreshSelUi.run();
                        return true;
                    }
                    case MotionEvent.ACTION_MOVE: {
                        if (touchIdx[0] >= 0 && touchIdx[0] < cands.size()) {
                            float[] p = cands.get(touchIdx[0]);
                            p[0] = Math.max(0, Math.min(screenW, rx)); p[1] = Math.max(0, Math.min(screenH, ry));
                            refreshSelUi.run();
                        } else if (draggingCross[0]) {
                            crossXY[0] = Math.max(0, Math.min(screenW, rx)); crossXY[1] = Math.max(0, Math.min(screenH, ry));
                            canvasView.invalidate();
                        }
                        return true;
                    }
                    case MotionEvent.ACTION_UP: {
                        if (touchIdx[0] >= 0) { touchIdx[0] = -1; refreshSelUi.run(); return true; }
                        if (draggingCross[0]) {
                            draggingCross[0] = false;
                            float px = Math.max(0, Math.min(screenW, crossXY[0])), py = Math.max(0, Math.min(screenH, crossXY[1]));
                            cands.add(new float[] { px, py });
                            pulses.add(new float[] { px, py, SystemClock.uptimeMillis() });
                            tip.setText("已加第 " + cands.size() + " 点（共 " + cands.size() + " 点）");
                            refreshSelUi.run();
                            tip.setText("已加第 " + cands.size() + " 点 · 再点空白处继续加");
                            return true;
                        }
                        return true;
                    }
                    case MotionEvent.ACTION_CANCEL: { touchIdx[0] = -1; draggingCross[0] = false; canvasView.invalidate(); return true; }
                }
                return true;
            }
        });
        modeBtn.setOnClickListener(new View.OnClickListener() { @Override public void onClick(View v) { modeRef[0] = modeRef[0].equals("sequence") ? "parallel" : "sequence"; refreshSelUi.run(); } });
        undoBtn.setOnClickListener(new View.OnClickListener() { @Override public void onClick(View v) { if (!cands.isEmpty()) { cands.remove(cands.size() - 1); if (selIdx[0] >= cands.size()) selIdx[0] = -1; refreshSelUi.run(); } } });
        clrBtn.setOnClickListener(new View.OnClickListener() { @Override public void onClick(View v) { cands.clear(); selIdx[0] = -1; refreshSelUi.run(); } });
        testBtn.setOnClickListener(new View.OnClickListener() { @Override public void onClick(View v) {
            if (cands.isEmpty()) { toast("先点屏幕加一个点"); return; }
            float[] p = (selIdx[0] >= 0 && selIdx[0] < cands.size()) ? cands.get(selIdx[0]) : cands.get(cands.size() - 1);
            testTapInternal(p[0], p[1]);
        } });
        upBtn.setOnClickListener(new View.OnClickListener() { @Override public void onClick(View v) { int s = selIdx[0]; if (s > 0 && s < cands.size()) { float[] tmp = cands.remove(s); cands.add(s - 1, tmp); selIdx[0] = s - 1; refreshSelUi.run(); } } });
        dnBtn.setOnClickListener(new View.OnClickListener() { @Override public void onClick(View v) { int s = selIdx[0]; if (s >= 0 && s < cands.size() - 1) { float[] tmp = cands.remove(s); cands.add(s + 1, tmp); selIdx[0] = s + 1; refreshSelUi.run(); } } });
        delBtn.setOnClickListener(new View.OnClickListener() { @Override public void onClick(View v) { int s = selIdx[0]; if (s >= 0 && s < cands.size()) { cands.remove(s); selIdx[0] = -1; refreshSelUi.run(); } } });
        cancelBtn.setOnClickListener(new View.OnClickListener() { @Override public void onClick(View v) {
            removeView(pickerView); pickerView = null; refreshMarkers(); sendState();
            try { MainActivity.postEvent("pickCancel", new JSONObject()); } catch (Exception ex) {}
        } });
        okBtn.setOnClickListener(new View.OnClickListener() { @Override public void onClick(View v) {
            JSONArray arr = new JSONArray();
            for (int i = 0; i < cands.size(); i++) {
                float[] p = cands.get(i);
                try { JSONObject o = new JSONObject(); o.put("x", round4(Math.max(0, Math.min(1, p[0] / screenW)))); o.put("y", round4(Math.max(0, Math.min(1, p[1] / screenH)))); arr.put(o); } catch (Exception ex) {}
            }
            removeView(pickerView); pickerView = null;
            try {
                JSONObject o = new JSONObject(); o.put("points", arr); o.put("multiMode", modeRef[0]);
                MainActivity.postEvent("pickedList", o);
            } catch (Exception ex) {}
            refreshMarkers(); sendState();
        } });
        pickerView = root;
        try { wm.addView(root, lpFull()); refreshMarkers(); } catch (Exception e) { pickerView = null; }
    }

    // ======================= 常驻点位圆圈标记层（穿透触摸，绝不挡手） =======================
    void syncMarkersFromCfg() {
        markerPoints = new JSONArray();
        JSONArray arr = clickerCfg != null ? clickerCfg.optJSONArray("points") : null;
        if (arr != null && arr.length() > 0) {
            markerPoints = arr;
        } else if (clickerCfg != null && clickerCfg.has("x")) {
            try { JSONObject p = new JSONObject(); p.put("x", clickerCfg.optDouble("x", 0.5)); p.put("y", clickerCfg.optDouble("y", 0.5)); markerPoints.put(p); } catch (Exception e) {}
        }
        if (clickerCfg != null) markerMultiMode = clickerCfg.optString("multiMode", "sequence");
        refreshMarkers();
    }

    void refreshMarkers() {
        if (handler == null || wm == null) return;
        handler.post(new Runnable() { @Override public void run() {
            refreshMetrics();
            boolean show = markerEnabled && markerPoints != null && markerPoints.length() > 0 && pickerView == null;
            if (!show) { removeView(markerView); markerView = null; return; }
            if (markerView != null) { markerView.invalidate(); return; }
            View mv = new View(HuXuhAccessibilityService.this) {
                @Override protected void onDraw(Canvas canvas) {
                    long now = SystemClock.uptimeMillis();
                    JSONArray arr = markerPoints;
                    int n = arr != null ? arr.length() : 0;
                    float[][] pts = new float[n][2];
                    for (int i = 0; i < n; i++) { JSONObject p = arr.optJSONObject(i); if (p != null) { pts[i][0] = (float) (p.optDouble("x", 0.5) * screenW); pts[i][1] = (float) (p.optDouble("y", 0.5) * screenH); } }
                    Paint ln = new Paint(Paint.ANTI_ALIAS_FLAG); ln.setColor(Color.parseColor("#80B8E356")); ln.setStrokeWidth(dp(2)); ln.setStyle(Paint.Style.STROKE);
                    if ("sequence".equals(markerMultiMode) && n > 1) {
                        Path lp = new Path(); lp.moveTo(pts[0][0], pts[0][1]);
                        for (int i = 1; i < n; i++) lp.lineTo(pts[i][0], pts[i][1]);
                        canvas.drawPath(lp, ln);
                    }
                    Paint fill = new Paint(Paint.ANTI_ALIAS_FLAG); fill.setColor(C_ACCENT); fill.setStyle(Paint.Style.FILL);
                    Paint ring = new Paint(Paint.ANTI_ALIAS_FLAG); ring.setColor(Color.parseColor("#E6141618")); ring.setStyle(Paint.Style.STROKE); ring.setStrokeWidth(dp(2));
                    Paint txt = new Paint(Paint.ANTI_ALIAS_FLAG); txt.setColor(C_ON_ACCENT); txt.setTextAlign(Paint.Align.CENTER); txt.setTextSize(dp(12)); txt.setFakeBoldText(true);
                    Paint.FontMetrics fm = txt.getFontMetrics();
                    for (int i = 0; i < n; i++) {
                        canvas.drawCircle(pts[i][0], pts[i][1], dp(14), ring);
                        canvas.drawCircle(pts[i][0], pts[i][1], dp(12.5f), fill);
                        canvas.drawText(String.valueOf(i + 1), pts[i][0], pts[i][1] - (fm.ascent + fm.descent) / 2f, txt);
                    }
                    // 脉冲反馈：每次连点命中该点，圆圈外扩一圈亮环（仅小圆环动，绝不闪全屏）
                    synchronized (markerPulses) {
                        Paint pl = new Paint(Paint.ANTI_ALIAS_FLAG); pl.setStyle(Paint.Style.STROKE); pl.setStrokeWidth(dp(2.5f));
                        for (int i = markerPulses.size() - 1; i >= 0; i--) {
                            float[] p = markerPulses.get(i);
                            float age = (now - p[2]) / 300f;
                            if (age >= 1f) { markerPulses.remove(i); continue; }
                            pl.setColor(Color.argb(Math.round(230 * (1f - age)), 184, 227, 86));
                            canvas.drawCircle(p[0], p[1], dp(14 + age * 24), pl);
                        }
                        if (!markerPulses.isEmpty()) postInvalidateDelayed(36);
                    }
                }
            };
            WindowManager.LayoutParams lp = lpFull(); lp.flags |= WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE;
            markerView = mv;
            try { wm.addView(mv, lp); } catch (Exception e) { markerView = null; }
        } });
    }

    void pulseMarker(final float px, final float py) {
        if (markerView == null) return;
        synchronized (markerPulses) {
            markerPulses.add(new float[] { px, py, SystemClock.uptimeMillis() });
            while (markerPulses.size() > 12) markerPulses.remove(0);
        }
        markerView.postInvalidate();
    }

    // ======================= 悬浮球（小孩照片圆形裁切，可拖动贴边） =======================
    public void setBallEnabled(final boolean on) {
        if (handler == null) return;
        handler.post(new Runnable() { @Override public void run() {
            ballEnabled = on;
            if (prefs != null) prefs.edit().putBoolean("ball_enabled", on).apply();
            if (on) applyModeVisibility();
            else {
                panelOpen = false;
                removeView(panelView); panelView = null;
                removeView(ballView); ballView = null;
                removeView(miniBarView); miniBarView = null;
            }
            sendState();
        } });
    }

    public boolean isBallEnabled() { return ballEnabled; }

    void showBall() {
        if (ballView != null || !ballEnabled) return;
        refreshMetrics();
        View ball = new View(this);
        Bitmap photo = loadPhoto();
        Bitmap rounded = roundBitmap(photo);
        GradientDrawable ring = new GradientDrawable();
        ring.setShape(GradientDrawable.OVAL);
        ring.setColor(rounded != null ? Color.TRANSPARENT : C_ACCENT);
        ring.setStroke(dp(1), Color.parseColor("#66EDEAE2"));
        if (rounded != null) ball.setBackground(new LayerDrawable(new android.graphics.drawable.Drawable[] { new BitmapDrawable(getResources(), rounded), ring }));
        else ball.setBackground(ring);
        ballX = Math.max(0, Math.min(screenW - dp(46), ballX));
        ballY = Math.max(0, Math.min(screenH - dp(46), ballY));
        ballParams = lpExact(dp(46), dp(46), ballX, ballY);
        final int slop = dp(6);
        final float[] down = new float[2];
        final int[] start = new int[2];
        final boolean[] moved = new boolean[1];
        ball.setOnTouchListener(new View.OnTouchListener() {
            @Override public boolean onTouch(View v, MotionEvent e) {
                switch (e.getActionMasked()) {
                    case MotionEvent.ACTION_DOWN:
                        down[0] = e.getRawX(); down[1] = e.getRawY();
                        start[0] = ballParams.x; start[1] = ballParams.y; moved[0] = false;
                        return true;
                    case MotionEvent.ACTION_MOVE:
                        int dx = Math.round(e.getRawX() - down[0]), dy = Math.round(e.getRawY() - down[1]);
                        if (Math.abs(dx) > slop || Math.abs(dy) > slop) moved[0] = true;
                        if (moved[0]) {
                            ballParams.x = Math.max(0, Math.min(screenW - ballParams.width, start[0] + dx));
                            ballParams.y = Math.max(0, Math.min(screenH - ballParams.height, start[1] + dy));
                            try { wm.updateViewLayout(v, ballParams); } catch (Exception ex) {}
                        }
                        return true;
                    case MotionEvent.ACTION_UP:
                        if (moved[0]) {
                            ballX = ballParams.x; ballY = ballParams.y;
                            if (prefs != null) prefs.edit().putInt("ball_x", ballX).putInt("ball_y", ballY).apply();
                        } else togglePanel();
                        return true;
                }
                return false;
            }
        });
        try { wm.addView(ball, ballParams); ballView = ball; ball.setAlpha(0f); ball.setScaleX(0.82f); ball.setScaleY(0.82f); ball.animate().alpha(1f).scaleX(1f).scaleY(1f).setDuration(220).setInterpolator(new android.view.animation.OvershootInterpolator(1.2f)).start(); } catch (Exception e) { ballView = null; }
    }

    // ======================= 悬浮小窗：原地更新不闪烁 + 极简/精简/全部/自定义 =======================
    public void setOverlayConfig(String json) {
        if (json == null || handler == null) return;
        final JSONObject o = parseJson(json);
        if (o == null) return;
        handler.post(new Runnable() { @Override public void run() { applyOverlayConfig(o); } });
    }

    void applyOverlayConfig(JSONObject o) {
        // 开关标志必须在 lastOverlayCfgRaw 去重判断之前生效（onServiceConnected 已预填过该字符串）
        applyPowerFlags(o);
        String raw = o.toString();
        if (raw.equals(lastOverlayCfgRaw)) return;
        lastOverlayCfgRaw = raw;
        overlayCfg = o;
        if (prefs != null) prefs.edit().putString("overlay_cfg", raw).apply();
        markerEnabled = o.optBoolean("showPointMarks", markerEnabled);
        try {
            if (o.has("multiMode")) clickerCfg.put("multiMode", o.optString("multiMode", "sequence"));
            if (o.has("intervalMs")) clickerCfg.put("intervalMs", o.optInt("intervalMs", 100));
            if (o.has("outputMode")) clickerCfg.put("outputMode", o.optString("outputMode", "tap"));
            if (o.has("points")) clickerCfg.put("points", o.optJSONArray("points"));
            if (o.has("returnToApp")) { pbCfg.put("returnToApp", o.optBoolean("returnToApp", true)); pbCfg.put("targetApp", o.optString("targetApp", pbCfg.optString("targetApp", ""))); }
        } catch (Exception e) {}
        syncMarkersFromCfg();
        applyModeVisibility();
        if (panelView != null) {
            String key = buildPanelKey();
            if (!key.equals(lastBuiltPanelKey)) rebuildPanelInPlace(key);
            else updatePanelUi();
        }
    }

    String ovMode() { return overlayCfg != null ? overlayCfg.optString("mode", "compact") : "compact"; }

    String prevNonMiniMode() {
        String m = overlayCfg != null ? overlayCfg.optString("prevMode", "compact") : "compact";
        return "mini".equals(m) ? "compact" : m;
    }

    String panelCfgMode() { String m = ovMode(); return "mini".equals(m) ? prevNonMiniMode() : m; }

    boolean moduleOn(String key) {
        String m = panelCfgMode();
        JSONObject mods = overlayCfg != null ? overlayCfg.optJSONObject("modules") : null;
        if (mods != null && mods.has(key)) return mods.optBoolean(key, true);
        return true;
    }

    boolean secCollapsed(String key) {
        JSONObject c = overlayCfg != null ? overlayCfg.optJSONObject("collapsed") : null;
        if (c != null && c.has(key)) return c.optBoolean(key, false);
        return false;
    }

    String buildPanelKey() {
        JSONObject mods = overlayCfg != null ? overlayCfg.optJSONObject("modules") : null;
        String modsSig = "";
        String[] ks = { "ck", "pts", "pb", "rec", "ai" };
        for (String k : ks) modsSig += k + (moduleOn(k) ? "1" : "0");
        return panelCfgMode() + "|" + modsSig + "|" + panelWidth();
    }

    void applyModeVisibility() {
        if (wm == null || handler == null) return;
        handler.post(new Runnable() { @Override public void run() {
            if ("mini".equals(ovMode())) {
                hidePanelSmooth();
                removeView(ballView); ballView = null;
                if (ballEnabled) showMiniBar();
            } else {
                removeView(miniBarView); miniBarView = null;
                if (ballEnabled && ballView == null) showBall();
                if (!ballEnabled && panelView == null) { removeView(miniBarView); miniBarView = null; showMiniBar(); }
            }
            refreshMarkers();
        } });
    }

    void rebuildPanelInPlace(String key) {
        // 仅在用户改模式/改自定义模块时重建结构；运行状态变化绝不调用这里
        WindowManager.LayoutParams old = panelView != null ? (WindowManager.LayoutParams) panelView.getLayoutParams() : null;
        int x = old != null ? old.x : panelX, y = old != null ? old.y : panelY;
        boolean wasOpen = panelView != null || panelOpen;
        removeView(panelView); panelView = null;
        lastBuiltPanelKey = key; lastPanelUiSig = "";
        if (!wasOpen) { panelOpen = false; return; }
        LinearLayout box = buildPanel();
        int pw = panelWidth();
        panelX = Math.max(0, Math.min(Math.max(0, screenW - pw), x)); panelY = Math.max(0, Math.min(screenH - dp(120), y));
        panelLp = lpExact(pw, WindowManager.LayoutParams.WRAP_CONTENT, panelX, panelY);
        panelView = box;
        try { wm.addView(box, panelLp); } catch (Exception e) { panelView = null; panelOpen = false; }
        updatePanelUi();
    }

    int panelWidth() {
        if (panelW <= 0) panelW = dp(220);
        return Math.max(dp(176), Math.min(Math.min(dp(360), Math.max(dp(176), screenW - dp(16))), panelW));
    }

    void setFloatModeLocal(String mode) {
        try {
            if (!"mini".equals(mode) && !"mini".equals(ovMode())) overlayCfg.put("prevMode", ovMode());
            overlayCfg.put("mode", mode);
            lastOverlayCfgRaw = overlayCfg.toString();
            if (prefs != null) prefs.edit().putString("overlay_cfg", lastOverlayCfgRaw).apply();
        } catch (Exception e) {}
        JSONObject o = new JSONObject();
        try { o.put("action", "setFloatMode"); o.put("mode", mode); } catch (Exception e) {}
        MainActivity.postEvent("overlayCmd", o);
        if ("mini".equals(mode)) {
            hidePanelSmooth();
            applyModeVisibility();
        } else {
            removeView(miniBarView); miniBarView = null;
            if (ballEnabled && ballView == null) showBall();
            panelOpen = true;
            int pw = panelWidth();
            int px = panelX >= 0 ? panelX : Math.max(dp(8), Math.min(Math.max(0, screenW - pw), ballX > screenW / 2 ? ballX - pw - dp(8) : ballX + dp(54)));
            int py = panelY >= 0 ? panelY : ballY;
            showPanelAt(px, py);
        }
    }

    void togglePanel() {
        if ("mini".equals(ovMode())) { setFloatModeLocal(prevNonMiniMode()); return; }
        if (panelView != null && panelOpen) {
            hidePanelSmooth();
            return;
        }
        removeView(miniBarView); miniBarView = null;
        int pw = panelWidth();
        int x = panelX >= 0 ? panelX : (ballX > screenW / 2 ? Math.max(dp(8), ballX - pw - dp(8)) : Math.min(screenW - pw - dp(8), ballX + dp(54)));
        int y = panelY >= 0 ? panelY : Math.max(dp(24), Math.min(ballY, screenH - dp(360)));
        panelOpen = true;
        showPanelAt(x, y);
    }

    void showPanelAt(int x, int y) {
        removeView(panelView); panelView = null;
        panelOpen = true;
        lastBuiltPanelKey = buildPanelKey(); lastPanelUiSig = "";
        LinearLayout box = buildPanel();
        int pw = panelWidth();
        panelX = Math.max(0, Math.min(Math.max(0, screenW - pw), x)); panelY = Math.max(0, Math.min(screenH - dp(120), y));
        panelLp = lpExact(pw, WindowManager.LayoutParams.WRAP_CONTENT, panelX, panelY);
        try { wm.addView(box, panelLp); panelView = box; } catch (Exception e) { panelView = null; panelOpen = false; return; }
        animateOverlayIn(box, 14f);
        ensureOverlaysTouchable();
        updatePanelUi();
        if (ckRunning) autoDodgeOverlays(cfgPointsPx());
        else if (pbActive) autoDodgeOverlays(playbackSamplePoints());
    }

    void refreshPanel() { updatePanelUi(); }

    LinearLayout row() {
        LinearLayout r = new LinearLayout(this); r.setOrientation(LinearLayout.HORIZONTAL); r.setGravity(Gravity.CENTER_VERTICAL);
        r.setPadding(0, dp(2), 0, 0); return r;
    }

    LinearLayout.LayoutParams rowLp(int weight) {
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, weight <= 0 ? 1f : (float) weight);
        lp.setMargins(dp(1.5f), dp(1.5f), dp(1.5f), dp(1.5f)); return lp;
    }

    GradientDrawable makeBg(int bgColor, int strokeColor, float radiusDp) {
        GradientDrawable g = new GradientDrawable(); g.setCornerRadius(dp(radiusDp)); g.setColor(bgColor);
        if (strokeColor != 0) g.setStroke(dp(1), strokeColor);
        return g;
    }

    TextView makeBtn(String text, int bgColor, int fgColor, int unused) {
        TextView tv = new TextView(this);
        tv.setText(text); tv.setTextColor(fgColor); tv.setTextSize(TypedValue.COMPLEX_UNIT_SP, 11.5f);
        tv.setGravity(Gravity.CENTER); tv.setPadding(dp(3), dp(5), dp(3), dp(5)); tv.setMinHeight(dp(34)); tv.setSingleLine(true);
        tv.setBackground(makeBg(bgColor, C_LINE, 8f)); tv.setClickable(true);
        attachPressFeedback(tv);
        return tv;
    }

    // 按下平滑缩小变暗，松开带回弹（返回 false 不影响 onClick 正常派发）
    void attachPressFeedback(final View v) {
        v.setOnTouchListener(new View.OnTouchListener() {
            @Override public boolean onTouch(View view, MotionEvent e) {
                switch (e.getActionMasked()) {
                    case MotionEvent.ACTION_DOWN:
                        try { v.performHapticFeedback(android.view.HapticFeedbackConstants.KEYBOARD_TAP); } catch (Exception ex) {}
                        v.animate().cancel();
                        v.animate().scaleX(0.95f).scaleY(0.95f).alpha(0.78f).setDuration(110)
                                .setInterpolator(new android.view.animation.DecelerateInterpolator()).start();
                        return false;
                    case MotionEvent.ACTION_UP:
                    case MotionEvent.ACTION_CANCEL:
                        v.animate().cancel();
                        v.animate().scaleX(1f).scaleY(1f).alpha(v.isEnabled() ? 1f : 0.42f).setDuration(190)
                                .setInterpolator(new android.view.animation.OvershootInterpolator(1.3f)).start();
                        return false;
                }
                return false;
            }
        });
    }

    // 悬浮层入场：轻微上移 + 淡入
    void animateOverlayIn(View v, float fromYdp) {
        if (v == null) return;
        v.animate().cancel();
        v.setAlpha(0f); v.setTranslationY(dp(fromYdp));
        v.animate().alpha(1f).translationY(0f).setDuration(230)
                .setInterpolator(new android.view.animation.DecelerateInterpolator(1.5f)).start();
    }

    void hidePanelSmooth() {
        panelOpen = false;
        final View pv = panelView;
        panelView = null;
        if (pv == null) return;
        pv.animate().cancel();
        pv.animate().alpha(0f).translationY(dp(10)).setDuration(150)
                .setInterpolator(new android.view.animation.AccelerateInterpolator())
                .withEndAction(new Runnable() { @Override public void run() { removeView(pv); } }).start();
    }

    void animateModalCardIn(final View backdrop, View card) {
        if (backdrop == null || card == null) return;
        backdrop.setAlpha(0f);
        backdrop.animate().alpha(1f).setDuration(190).start();
        card.setAlpha(0f); card.setScaleX(0.92f); card.setScaleY(0.92f); card.setTranslationY(dp(12));
        card.animate().alpha(1f).scaleX(1f).scaleY(1f).translationY(0f).setDuration(250)
                .setInterpolator(new android.view.animation.DecelerateInterpolator(1.4f)).start();
    }

    void fadeOutOverlayView(View v) {
        if (v == null) return;
        v.animate().cancel();
        v.animate().alpha(0f).setDuration(170).withEndAction(new Runnable() {
            final View target = v;
            @Override public void run() { removeView(target); }
        }).start();
    }

    void closeScriptListSmooth() {
        View v = scriptListView;
        scriptListView = null;
        fadeOutOverlayView(v);
    }

    void closeAiPromptSmooth() {
        View v = aiPromptView;
        aiPromptView = null;
        try { android.view.inputmethod.InputMethodManager imm = (android.view.inputmethod.InputMethodManager) getSystemService(INPUT_METHOD_SERVICE); if (imm != null) imm.hideSoftInputFromWindow(v.getWindowToken(), 0); } catch (Exception e) {}
        fadeOutOverlayView(v);
    }

    // 按住移动超 9dp 即拖动窗口并消费事件（不触发 onClick）；原地轻点则交回控件处理点击/折叠
    void attachDragOrTap(View v, final boolean isMini) {
        v.setOnTouchListener(new View.OnTouchListener() {
            float dx0, dy0; int sx, sy; boolean dragging = false;
            @Override public boolean onTouch(View view, MotionEvent e) {
                WindowManager.LayoutParams lp = isMini ? miniLp : panelLp;
                View target = isMini ? miniBarView : panelView;
                if (lp == null || target == null) return false;
                switch (e.getActionMasked()) {
                    case MotionEvent.ACTION_DOWN:
                        dx0 = e.getRawX(); dy0 = e.getRawY(); sx = lp.x; sy = lp.y; dragging = false; view.setAlpha(0.8f);
                        return false;
                    case MotionEvent.ACTION_MOVE: {
                        float mx = e.getRawX() - dx0, my = e.getRawY() - dy0;
                        if (!dragging && Math.hypot(mx, my) > dp(9)) { dragging = true; view.setPressed(false); }
                        if (dragging) {
                            int w = lp.width > 0 ? lp.width : panelWidth();
                            lp.x = Math.max(0, Math.min(Math.max(0, screenW - w), sx + Math.round(mx)));
                            lp.y = Math.max(0, Math.min(screenH - dp(50), sy + Math.round(my)));
                            try { wm.updateViewLayout(target, lp); } catch (Exception ex) {}
                            return true;
                        }
                        return false;
                    }
                    case MotionEvent.ACTION_UP:
                    case MotionEvent.ACTION_CANCEL:
                        view.setAlpha(view.isEnabled() ? 1f : 0.42f);
                        if (dragging) {
                            dragging = false;
                            if (prefs != null) {
                                if (isMini) { miniX = lp.x; miniY = lp.y; prefs.edit().putInt("mini_x", miniX).putInt("mini_y", miniY).apply(); }
                                else { panelX = lp.x; panelY = lp.y; prefs.edit().putInt("panel_x", panelX).putInt("panel_y", panelY).apply(); }
                            }
                            return true;
                        }
                        return false;
                }
                return false;
            }
        });
    }

    boolean guardRecBusy() {
        if (recActive) { toast("正在录制手势，先点「停止并保存」结束录制"); return true; }
        return false;
    }

    TextView regBtn(String key, String text) { TextView tv = makeBtn(text, C_CARD2, C_TEXT, 0); pBtns.put(key, tv); return tv; }

    void styleBtn(String key, String label, String kind, boolean enabled) {
        TextView tv = pBtns.get(key); if (tv == null) return;
        if (!label.contentEquals(tv.getText())) tv.setText(label);
        String sig = kind + (enabled ? "1" : "0");
        Object tag = tv.getTag();
        if (!(tag instanceof String) || !sig.equals(tag)) {
            int bg = C_CARD2, fg = C_TEXT, border = C_LINE;
            if ("pri".equals(kind)) { bg = C_ACCENT; fg = C_ON_ACCENT; border = C_ACCENT; }
            else if ("dan".equals(kind)) { bg = C_DANGER; fg = C_ON_DANGER; border = C_DANGER; }
            else if ("out".equals(kind)) { bg = C_CARD2; fg = C_ACCENT; border = C_ACCENT; }
            else if ("dark".equals(kind)) { bg = Color.parseColor("#141618"); fg = C_TEXT2; border = C_LINE; }
            tv.setBackground(makeBg(bg, border, 8f)); tv.setTextColor(fg); tv.setTag(sig);
        }
        if (tv.isEnabled() != enabled) tv.setEnabled(enabled);
        float a = enabled ? 1f : 0.42f; if (tv.getAlpha() != a) tv.setAlpha(a);
    }

    void attachDrag(View v, final boolean isMini) {
        v.setOnTouchListener(new View.OnTouchListener() {
            float dx0, dy0; int sx, sy;
            @Override public boolean onTouch(View v, MotionEvent e) {
                switch (e.getActionMasked()) {
                    case MotionEvent.ACTION_DOWN: {
                        dx0 = e.getRawX(); dy0 = e.getRawY();
                        WindowManager.LayoutParams lp = isMini ? miniLp : panelLp;
                        sx = lp != null ? lp.x : 0; sy = lp != null ? lp.y : 0; return true;
                    }
                    case MotionEvent.ACTION_MOVE: {
                        WindowManager.LayoutParams lp = isMini ? miniLp : panelLp; View target = isMini ? miniBarView : panelView;
                        if (lp == null || target == null) return true;
                        int maxX = Math.max(0, screenW - (lp.width > 0 ? lp.width : panelWidth()));
                        lp.x = Math.max(0, Math.min(maxX, sx + Math.round(e.getRawX() - dx0)));
                        lp.y = Math.max(0, Math.min(screenH - dp(60), sy + Math.round(e.getRawY() - dy0)));
                        try { wm.updateViewLayout(target, lp); } catch (Exception ex) {}
                        return true;
                    }
                    case MotionEvent.ACTION_UP:
                    case MotionEvent.ACTION_CANCEL: {
                        WindowManager.LayoutParams lp = isMini ? miniLp : panelLp;
                        if (prefs != null && lp != null) {
                            if (isMini) { miniX = lp.x; miniY = lp.y; prefs.edit().putInt("mini_x", miniX).putInt("mini_y", miniY).apply(); }
                            else { panelX = lp.x; panelY = lp.y; prefs.edit().putInt("panel_x", panelX).putInt("panel_y", panelY).apply(); }
                        }
                        return true;
                    }
                }
                return false;
            }
        });
    }

    void showMiniBar() {
        if (miniBarView != null || wm == null) return;
        refreshMetrics();
        LinearLayout bar = new LinearLayout(this);
        bar.setOrientation(LinearLayout.HORIZONTAL); bar.setGravity(Gravity.CENTER_VERTICAL); bar.setClickable(true);
        bar.setBackground(makeBg(Color.parseColor("#F224272A"), C_LINE, 24f));
        bar.setPadding(dp(4), dp(4), dp(4), dp(4));
        attachDragOrTap(bar, true);

        IconView grip = new IconView(this); grip.kind = ICON_GRIP; grip.color = C_TEXT2; grip.setColor(C_TEXT2);
        LinearLayout.LayoutParams gLp = new LinearLayout.LayoutParams(dp(24), dp(40));
        bar.addView(grip, gLp); attachDrag(grip, true);

        miniPlayIcon = new IconView(this); miniPlayIcon.setKind(ICON_PLAY); miniPlayIcon.setColor(C_ON_ACCENT);
        miniPlayIcon.setBackground(makeBg(C_ACCENT, C_ACCENT, 14f));
        LinearLayout.LayoutParams pLp = new LinearLayout.LayoutParams(dp(44), dp(40)); pLp.setMargins(dp(2), 0, dp(2), 0);
        bar.addView(miniPlayIcon, pLp);
        miniPlayIcon.setOnClickListener(new View.OnClickListener() { @Override public void onClick(View v) {
            if (ckRunning) stopClickerInternal(true);
            else if (pbActive) stopPlaybackInternal(true);
            else if (recActive) stopRecord(true);
            else startClickerInternal(clickerCfg);
        } });

        miniEstIcon = new IconView(this); miniEstIcon.kind = ICON_ESTOP; miniEstIcon.setColor(C_DANGER);
        miniEstIcon.setBackground(makeBg(C_CARD2, C_DANGER, 14f));
        LinearLayout.LayoutParams eLp = new LinearLayout.LayoutParams(dp(44), dp(40)); eLp.setMargins(dp(2), 0, dp(2), 0);
        bar.addView(miniEstIcon, eLp);
        miniEstIcon.setOnClickListener(new View.OnClickListener() { @Override public void onClick(View v) { stopAll(); toast("已急停全部任务"); } });

        miniExpIcon = new IconView(this); miniExpIcon.kind = ICON_EXPAND; miniExpIcon.setColor(C_TEXT);
        miniExpIcon.setBackground(makeBg(C_CARD2, C_LINE, 14f));
        LinearLayout.LayoutParams xLp = new LinearLayout.LayoutParams(dp(38), dp(40)); xLp.setMargins(dp(2), 0, 0, 0);
        bar.addView(miniExpIcon, xLp);
        miniExpIcon.setOnClickListener(new View.OnClickListener() { @Override public void onClick(View v) { setFloatModeLocal(prevNonMiniMode()); } });

        int w = dp(166), h = dp(48);
        miniX = prefs != null ? prefs.getInt("mini_x", -1) : -1; miniY = prefs != null ? prefs.getInt("mini_y", -1) : -1;
        if (miniX < 0 || miniY < 0) { int[] pos = safeCornerPos(w, h); miniX = pos[0]; miniY = pos[1]; }
        miniX = Math.max(0, Math.min(Math.max(0, screenW - w), miniX)); miniY = Math.max(0, Math.min(Math.max(0, screenH - h), miniY));
        miniLp = lpExact(w, h, miniX, miniY);
        attachPressFeedback(miniPlayIcon); attachPressFeedback(miniEstIcon); attachPressFeedback(miniExpIcon);
        lastMiniPlayKind[0] = -1;
        miniBarView = bar;
        try { wm.addView(bar, miniLp); } catch (Exception e) { miniBarView = null; return; }
        animateOverlayIn(bar, 10f);
        updateMiniBarUi();
    }

    void updateMiniBarUi() {
        if (miniBarView == null || miniPlayIcon == null) return;
        int kind = (ckRunning || pbActive) ? ICON_STOP : (recActive ? ICON_STOP : ICON_PLAY);
        if (lastMiniPlayKind[0] != kind) {
            lastMiniPlayKind[0] = kind;
            miniPlayIcon.setKind(kind);
            boolean running = (kind == ICON_STOP);
            miniPlayIcon.setColor(running ? C_ON_DANGER : C_ON_ACCENT);
            miniPlayIcon.setBackground(makeBg(running ? C_DANGER : C_ACCENT, running ? C_DANGER : C_ACCENT, 14f));
        }
        miniPlayIcon.setAlpha((kind == ICON_STOP || (masterPowerOn && brClicker)) ? 1f : 0.42f);
    }

    // 自动挑一个不压点位、不挡正中央的屏幕角落放运行条
    int[] safeCornerPos(int w, int h) {
        int margin = dp(12), top = dp(64), bottom = screenH - dp(80);
        int[][] cand = { { screenW - w - margin, top }, { margin, top }, { screenW - w - margin, bottom - h }, { margin, bottom - h }, { (screenW - w) / 2, top } };
        JSONArray pts = clickerCfg.optJSONArray("points");
        int bestIdx = 0; double bestMinD = -1;
        for (int i = 0; i < cand.length; i++) {
            double minD = Double.MAX_VALUE;
            if (pts != null) {
                for (int j = 0; j < pts.length(); j++) {
                    JSONObject p = pts.optJSONObject(j); if (p == null) continue;
                    double px = p.optDouble("x", 0.5) * screenW, py = p.optDouble("y", 0.5) * screenH;
                    double dx = Math.max(0, Math.max(cand[i][0] - px, px - (cand[i][0] + w)));
                    double dy = Math.max(0, Math.max(cand[i][1] - py, py - (cand[i][1] + h)));
                    minD = Math.min(minD, Math.hypot(dx, dy));
                }
            }
            if (pts == null || pts.length() == 0) minD = 0;
            if (minD > bestMinD) { bestMinD = minD; bestIdx = i; }
        }
        return cand[bestIdx];
    }

    void postOverlayCmd(String action, JSONObject extra) {
        try { JSONObject o = extra != null ? extra : new JSONObject(); o.put("action", action); MainActivity.postEvent("overlayCmd", o); } catch (Exception e) {}
    }

    void saveClickerCfgLocal() {
        syncMarkersFromCfg(); updatePanelUi(); updateMiniBarUi();
        if (pbCheckpoint != null) { try { pbCheckpoint.put("ts", System.currentTimeMillis()); } catch (Exception e) {} }
        sendStateQuietPanel();
    }

    void sendStateQuietPanel() {
        if (handler == null) return;
        stateSeq++; JSONObject o; try { o = new JSONObject(stateJson()); } catch (Exception e) { o = new JSONObject(); }
        MainActivity.postEvent("state", o);
    }

    JSONObject secOverride = null;
    boolean secCollapsedEffective(String key) {
        if (secOverride == null) {
            secOverride = parseJson(prefs != null ? prefs.getString("sec_override", "{}") : "{}");
            if (secOverride == null) secOverride = new JSONObject();
        }
        if (secOverride.has(key)) return secOverride.optBoolean(key, false);
        return secCollapsed(key);
    }

    void toggleSecLocal(String key) {
        if (secOverride == null) secOverride = new JSONObject();
        boolean nowC = secCollapsedEffective(key);
        try { secOverride.put(key, !nowC); } catch (Exception e) {}
        if (prefs != null) prefs.edit().putString("sec_override", secOverride.toString()).apply();
        updatePanelUi();
        JSONObject o = new JSONObject(); try { o.put("key", key); o.put("val", !nowC); } catch (Exception e) {}
        postOverlayCmd("toggleSec", o);
    }

    LinearLayout groupSec(String key, String title) {
        LinearLayout wrap = new LinearLayout(this); wrap.setOrientation(LinearLayout.VERTICAL);
        wrap.setPadding(0, dp(2), 0, dp(2));
        TextView head = makeBtn(title, Color.parseColor("#1F2326"), C_TEXT, 0);
        head.setGravity(Gravity.CENTER_VERTICAL | Gravity.LEFT); head.setPadding(dp(8), dp(4), dp(8), dp(4)); head.setMinHeight(dp(30));
        head.setTextSize(TypedValue.COMPLEX_UNIT_SP, 11.5f);
        pBtns.put("secHead:" + key, head);
        wrap.addView(head, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        LinearLayout body = new LinearLayout(this); body.setOrientation(LinearLayout.VERTICAL); body.setPadding(dp(2), 0, dp(2), 0);
        pBodies.put(key, body); pSecs.put(key, wrap);
        wrap.addView(body, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        attachDragOrTap(head, false);
        head.setOnClickListener(new View.OnClickListener() { @Override public void onClick(View v) { toggleSecLocal(key); } });
        return wrap;
    }

    LinearLayout buildPanel() {
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setBackground(makeBg(Color.parseColor("#F224272A"), C_LINE, 14f));
        box.setPadding(dp(8), dp(6), dp(8), dp(8)); box.setClickable(true);
        attachDragOrTap(box, false);
        pBtns.clear(); pSecs.clear(); pBodies.clear();

        // 顶行：拖拽手柄 + 标题 + 收起
        LinearLayout h1 = row();
        LinearLayout dragBox = new LinearLayout(this); dragBox.setOrientation(LinearLayout.HORIZONTAL); dragBox.setGravity(Gravity.CENTER_VERTICAL);
        IconView grip = new IconView(this); grip.kind = ICON_GRIP; grip.setColor(C_TEXT2);
        dragBox.addView(grip, new LinearLayout.LayoutParams(dp(20), dp(26)));
        TextView title = new TextView(this); title.setText("huXuh · 悬浮"); title.setTextColor(C_TEXT); title.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12.5f); title.setTypeface(Typeface.DEFAULT_BOLD);
        dragBox.addView(title, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        attachDragOrTap(dragBox, false);
        h1.addView(dragBox, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        TextView xBtn = regBtn("close", "×"); xBtn.setTextSize(TypedValue.COMPLEX_UNIT_SP, 16f);
        xBtn.setOnClickListener(new View.OnClickListener() { @Override public void onClick(View v) { hidePanelSmooth(); } });
        h1.addView(xBtn, new LinearLayout.LayoutParams(dp(32), dp(30)));
        box.addView(h1);

        // 模式切换行：极简图标 / 精简 / 全部 / 自定
        LinearLayout h2 = row();
        String[] mKeys = { "mini", "compact", "full", "custom" };
        String[] mLabels = { "极简", "精简", "全部", "自定" };
        for (int i = 0; i < mKeys.length; i++) {
            final String mk = mKeys[i];
            TextView mb = regBtn("mode:" + mk, mLabels[i]); mb.setMinHeight(dp(30)); mb.setTextSize(TypedValue.COMPLEX_UNIT_SP, 11f);
            mb.setOnClickListener(new View.OnClickListener() { @Override public void onClick(View v) {
                if ("custom".equals(mk)) { setFloatModeLocal("custom"); openAppSettingsSection(); }
                else setFloatModeLocal(mk);
            } });
            h2.addView(mb, rowLp(1));
        }
        box.addView(h2);

        pStatus = new TextView(this); pStatus.setText(statusText()); pStatus.setTextColor(C_TEXT2); pStatus.setTextSize(TypedValue.COMPLEX_UNIT_SP, 11f);
        pStatus.setSingleLine(true); pStatus.setPadding(dp(2), dp(4), dp(2), dp(4));
        attachDragOrTap(pStatus, false);
        box.addView(pStatus);

        if (moduleOn("ck")) {
            LinearLayout s = groupSec("ck", "连点");
            LinearLayout body = (LinearLayout) s.getChildAt(1);
            LinearLayout r1 = row();
            TextView bCk = regBtn("ck", "▶ 开始连点"); bCk.setOnClickListener(new View.OnClickListener() { @Override public void onClick(View v) { if (guardRecBusy()) return; if (ckRunning) stopClickerInternal(true); else startClickerInternal(clickerCfg); } });
            TextView bCkp = regBtn("ckPause", "暂停"); bCkp.setOnClickListener(new View.OnClickListener() { @Override public void onClick(View v) { if (!ckRunning) { toast("连点当前未在运行"); return; } if (ckPaused) resumeClickerInternal(); else pauseClickerInternal(); } });
            r1.addView(bCk, rowLp(2)); r1.addView(bCkp, rowLp(1)); body.addView(r1);
            LinearLayout r2 = row();
            int[] ivs = { 50, 100, 200, 500 };
            for (int i = 0; i < ivs.length; i++) { final int iv = ivs[i]; TextView b = regBtn("iv" + iv, iv + "ms"); b.setMinHeight(dp(32)); b.setTextSize(TypedValue.COMPLEX_UNIT_SP, 11f);
                b.setOnClickListener(new View.OnClickListener() { @Override public void onClick(View v) { try { clickerCfg.put("intervalMs", iv); } catch (Exception e) {} saveClickerCfgLocal(); JSONObject o = new JSONObject(); try { o.put("ms", iv); } catch (Exception e) {} postOverlayCmd("setInterval", o); } });
                r2.addView(b, rowLp(1)); }
            body.addView(r2);
            LinearLayout r3 = row();
            TextView bOut = regBtn("ckOut", "输出：轻点");
            bOut.setOnClickListener(new View.OnClickListener() { @Override public void onClick(View v) {
                String cur = clickerCfg.optString("outputMode", "tap"); String nxt = "tap".equals(cur) ? "hold" : ("hold".equals(cur) ? "double" : "tap");
                try { clickerCfg.put("outputMode", nxt); if ("hold".equals(nxt) && clickerCfg.optLong("holdMs", 0) <= 0) clickerCfg.put("holdMs", 200); } catch (Exception e) {}
                saveClickerCfgLocal(); JSONObject o = new JSONObject(); try { o.put("mode", nxt); } catch (Exception e) {} postOverlayCmd("setOutputMode", o);
            } });
            TextView bTry = regBtn("ckTry", "试按 1 点");
            bTry.setOnClickListener(new View.OnClickListener() { @Override public void onClick(View v) {
                if (!canNativeStart("clicker", true)) return;
                ArrayList<float[]> ps = cfgPointsPx(); if (ps.isEmpty()) { toast("还没有点位，先点「加点位」"); return; }
                testTapInternal(ps.get(0)[0], ps.get(0)[1]);
            } });
            r3.addView(bOut, rowLp(1)); r3.addView(bTry, rowLp(1)); body.addView(r3);
            box.addView(s);
        }

        if (moduleOn("pts")) {
            LinearLayout s = groupSec("pts", "点位与顺序");
            LinearLayout body = (LinearLayout) s.getChildAt(1);
            LinearLayout r1 = row();
            TextView bAdd = regBtn("addPt", "＋ 加连点点位");
            bAdd.setOnClickListener(new View.OnClickListener() { @Override public void onClick(View v) { showPickerInternal(null); } });
            TextView bOrd = regBtn("order", "先后点");
            bOrd.setOnClickListener(new View.OnClickListener() { @Override public void onClick(View v) {
                String cur = clickerCfg.optString("multiMode", "sequence"); String nxt = cur.equals("sequence") ? "parallel" : "sequence";
                try { clickerCfg.put("multiMode", nxt); } catch (Exception e) {}
                saveClickerCfgLocal(); JSONObject o = new JSONObject(); try { o.put("mode", nxt); } catch (Exception e) {} postOverlayCmd("setMultiMode", o);
            } });
            r1.addView(bAdd, rowLp(1)); r1.addView(bOrd, rowLp(1)); body.addView(r1);
            TextView info = regBtn("ptsInfo", ""); info.setGravity(Gravity.CENTER_VERTICAL | Gravity.LEFT); info.setBackgroundColor(Color.TRANSPARENT); info.setTextColor(C_TEXT2); info.setMinHeight(dp(26)); info.setPadding(dp(4), 0, dp(4), 0); info.setClickable(false);
            body.addView(info);
            LinearLayout r2 = row();
            TextView bMk = regBtn("marks", "标记：开");
            bMk.setOnClickListener(new View.OnClickListener() { @Override public void onClick(View v) { markerEnabled = !markerEnabled; saveOverlayFlag("showPointMarks", markerEnabled); refreshMarkers(); updatePanelUi(); postOverlayCmd("toggleMarks", null); } });
            TextView bUndo = regBtn("undoPt", "减一点");
            bUndo.setOnClickListener(new View.OnClickListener() { @Override public void onClick(View v) { ArrayList<float[]> ps = cfgPointsPx(); if (!ps.isEmpty()) { ps.remove(ps.size() - 1); writePointsToCfg(ps); saveClickerCfgLocal(); postOverlayCmd("pointsChanged", pointsMetaJson()); } else toast("还没有点位可减"); } });
            TextView bClr = regBtn("clearPt", "清空点");
            bClr.setOnClickListener(new View.OnClickListener() { @Override public void onClick(View v) { if (cfgPointsPx().isEmpty()) { toast("点位已经是空的"); return; } ArrayList<float[]> ps = new ArrayList<float[]>(); writePointsToCfg(ps); saveClickerCfgLocal(); postOverlayCmd("pointsChanged", pointsMetaJson()); } });
            r2.addView(bMk, rowLp(1)); r2.addView(bUndo, rowLp(1)); r2.addView(bClr, rowLp(1)); body.addView(r2);
            box.addView(s);
        }

        if (moduleOn("pb")) {
            LinearLayout s = groupSec("pb", "录制与回放");
            LinearLayout body = (LinearLayout) s.getChildAt(1);
            LinearLayout r0 = row();
            TextView bPrev = regBtn("scPrev", "‹"); bPrev.setOnClickListener(new View.OnClickListener() { @Override public void onClick(View v) { cycleScript(-1); } });
            TextView bCur = regBtn("scCur", "点选脚本"); bCur.setOnClickListener(new View.OnClickListener() { @Override public void onClick(View v) { showScriptListOverlay(); } });
            TextView bNext = regBtn("scNext", "›"); bNext.setOnClickListener(new View.OnClickListener() { @Override public void onClick(View v) { cycleScript(1); } });
            r0.addView(bPrev, new LinearLayout.LayoutParams(dp(34), ViewGroup.LayoutParams.WRAP_CONTENT)); r0.addView(bCur, rowLp(1)); r0.addView(bNext, new LinearLayout.LayoutParams(dp(34), ViewGroup.LayoutParams.WRAP_CONTENT));
            body.addView(r0);
            LinearLayout r1 = row();
            TextView bPb = regBtn("pb", "▶ 回放"); bPb.setOnClickListener(new View.OnClickListener() { @Override public void onClick(View v) { if (guardRecBusy()) return; if (pbActive) stopPlaybackInternal(true); else startPlaybackInternal(pbCfg); } });
            TextView bPbp = regBtn("pbPause", "暂停"); bPbp.setOnClickListener(new View.OnClickListener() { @Override public void onClick(View v) { if (!pbActive) { toast("当前没有正在回放的脚本"); return; } if (pbPaused) resumePlaybackInternal(); else pausePlaybackInternal(); } });
            r1.addView(bPb, rowLp(2)); r1.addView(bPbp, rowLp(1)); body.addView(r1);
            LinearLayout r2 = row();
            TextView bCont = regBtn("cont", "接着上次"); bCont.setOnClickListener(new View.OnClickListener() { @Override public void onClick(View v) { continuePlaybackInternal(); } });
            TextView bOrig = regBtn("origin", "回原页回放");
            bOrig.setOnClickListener(new View.OnClickListener() { @Override public void onClick(View v) {
                if (guardRecBusy()) return;
                JSONArray evs = pbCfg != null ? pbCfg.optJSONArray("events") : null;
                if (evs == null || evs.length() == 0) { toast("还没有可回放的脚本，先点上方选脚本"); return; }
                try { pbCfg.put("returnToApp", true); } catch (Exception e) {}
                if (pbActive) stopPlaybackInternal(false, true);
                startPlaybackInternal(pbCfg, 0);
            } });
            r2.addView(bCont, rowLp(1)); r2.addView(bOrig, rowLp(1)); body.addView(r2);
            LinearLayout r3 = row();
            TextView bRec = regBtn("rec", "● 录制手势");
            bRec.setOnClickListener(new View.OnClickListener() { @Override public void onClick(View v) { if (recActive) stopRecord(true); else startRecordInternal(); } });
            r3.addView(bRec, rowLp(1)); body.addView(r3);
            box.addView(s);
        }

        if (moduleOn("ai")) {
            LinearLayout s = groupSec("ai", "AI 工具");
            LinearLayout body = (LinearLayout) s.getChildAt(1);
            LinearLayout r1 = row();
            TextView bScr = regBtn("aiScreen", "AI 识别屏幕"); bScr.setOnClickListener(new View.OnClickListener() { @Override public void onClick(View v) { if (aiBusy) { toast("AI 正在处理上一条，请稍候…"); return; } triggerFloatAiScreen(); } });
            TextView bMac = regBtn("aiMacro", "AI 宏"); bMac.setOnClickListener(new View.OnClickListener() { @Override public void onClick(View v) { if (aiBusy) { toast("AI 正在生成中，请稍候…"); return; } triggerFloatAiMacro(); } });
            r1.addView(bScr, rowLp(1)); r1.addView(bMac, rowLp(1)); body.addView(r1);
            box.addView(s);
        }

        // 底部固定：急停永远可见、永远大按钮、绝不被折叠
        LinearLayout sr1 = row(); sr1.setPadding(0, dp(4), 0, 0);
        TextView bUni = regBtn("uni", "统一触发");
        bUni.setOnClickListener(new View.OnClickListener() { @Override public void onClick(View v) {
            if (ckRunning || pbActive || recActive) { stopAll(); return; }
            if (!masterPowerOn) { toast("总开关已关闭 · 先打开总开关"); return; }
            boolean hasEv = pbCfg != null && pbCfg.optJSONArray("events") != null && pbCfg.optJSONArray("events").length() > 0;
            if (brMacro && hasEv) { startPlaybackInternal(pbCfg); }
            else if (brClicker) { startClickerInternal(clickerCfg); }
            else if (brMacro) { toast("还没有可回放的脚本"); }
            else { toast("连点与宏支路均已关闭"); }
        } });
        TextView bEst = regBtn("estop", "■ 急停"); bEst.setMinHeight(dp(40)); bEst.setTextSize(TypedValue.COMPLEX_UNIT_SP, 12.5f);
        bEst.setOnClickListener(new View.OnClickListener() { @Override public void onClick(View v) { stopAll(); toast("已急停全部任务"); } });
        sr1.addView(bUni, rowLp(1)); sr1.addView(bEst, rowLp(1));
        box.addView(sr1);

        LinearLayout sr2 = row();
        TextView bOpen = regBtn("open", "打开主界面");
        bOpen.setOnClickListener(new View.OnClickListener() { @Override public void onClick(View v) { hidePanelSmooth(); bringMainFront(); } });
        TextView bHide = regBtn("hide", "收起");
        bHide.setOnClickListener(new View.OnClickListener() { @Override public void onClick(View v) { hidePanelSmooth(); } });
        sr2.addView(bOpen, rowLp(1)); sr2.addView(bHide, rowLp(1));
        final View resize = new View(this) {
            @Override protected void onDraw(Canvas canvas) {
                Paint p = new Paint(Paint.ANTI_ALIAS_FLAG); p.setColor(C_TEXT2); p.setStrokeWidth(dp(1.5f));
                float w = getWidth(), h = getHeight();
                canvas.drawLine(w - dp(4), h - dp(14), w - dp(4), h - dp(4), p);
                canvas.drawLine(w - dp(14), h - dp(4), w - dp(4), h - dp(4), p);
                canvas.drawLine(w - dp(9), h - dp(10), w - dp(9), h - dp(8), p);
            }
        };
        resize.setOnTouchListener(new View.OnTouchListener() {
            float dx0; int sw0;
            @Override public boolean onTouch(View v, MotionEvent e) {
                switch (e.getActionMasked()) {
                    case MotionEvent.ACTION_DOWN: dx0 = e.getRawX(); sw0 = panelWidth(); return true;
                    case MotionEvent.ACTION_MOVE: {
                        int nw = Math.max(dp(176), Math.min(Math.min(dp(360), Math.max(dp(176), screenW - dp(16))), sw0 + Math.round(e.getRawX() - dx0)));
                        if (nw != panelW) {
                            panelW = nw;
                            if (panelView != null && panelLp != null) {
                                panelLp.width = panelW;
                                if (panelLp.x + panelW > screenW) panelLp.x = Math.max(0, screenW - panelW);
                                panelX = panelLp.x;
                                try { wm.updateViewLayout(panelView, panelLp); } catch (Exception ex) {}
                            }
                        }
                        return true;
                    }
                    case MotionEvent.ACTION_UP:
                    case MotionEvent.ACTION_CANCEL:
                        if (prefs != null) prefs.edit().putInt("panel_w", panelW).putInt("panel_x", panelX).apply();
                        return true;
                }
                return false;
            }
        });
        LinearLayout.LayoutParams rlp = new LinearLayout.LayoutParams(dp(32), dp(32)); rlp.setMargins(dp(2), 0, 0, 0);
        sr2.addView(resize, rlp);
        box.addView(sr2);
        return box;
    }

    ArrayList<float[]> cfgPointsPx() {
        ArrayList<float[]> out = new ArrayList<float[]>();
        JSONArray arr = clickerCfg.optJSONArray("points");
        if (arr != null && arr.length() > 0) { for (int i = 0; i < arr.length(); i++) { JSONObject p = arr.optJSONObject(i); if (p != null) out.add(new float[] { (float) (p.optDouble("x", 0.5) * screenW), (float) (p.optDouble("y", 0.5) * screenH) }); } }
        else if (clickerCfg.has("x")) out.add(new float[] { (float) (clickerCfg.optDouble("x", 0.5) * screenW), (float) (clickerCfg.optDouble("y", 0.5) * screenH) });
        return out;
    }

    void writePointsToCfg(ArrayList<float[]> ps) {
        try {
            JSONArray arr = new JSONArray();
            for (int i = 0; i < ps.size(); i++) { JSONObject o = new JSONObject(); o.put("x", round4(ps.get(i)[0] / screenW)); o.put("y", round4(ps.get(i)[1] / screenH)); arr.put(o); }
            clickerCfg.put("points", arr);
            if (ps.isEmpty()) clickerCfg.put("pointSet", false); else { clickerCfg.put("x", round4(ps.get(0)[0] / screenW)); clickerCfg.put("y", round4(ps.get(0)[1] / screenH)); clickerCfg.put("pointSet", true); }
        } catch (Exception e) {}
    }

    JSONObject pointsMetaJson() { JSONObject o = new JSONObject(); try { o.put("points", clickerCfg.optJSONArray("points")); } catch (Exception e) {} return o; }

    void saveOverlayFlag(String key, boolean val) {
        try { overlayCfg.put(key, val); lastOverlayCfgRaw = overlayCfg.toString(); if (prefs != null) prefs.edit().putString("overlay_cfg", lastOverlayCfgRaw).apply(); } catch (Exception e) {}
    }

    void updatePanelUi() {
        if (panelView == null || !panelOpen) { updateMiniBarUi(); return; }
        String mode = panelCfgMode();
        int cpIdx = -1;
        if (pbPaused) cpIdx = pbIdx;
        else if (pbCheckpoint != null) cpIdx = pbCheckpoint.optInt("idx", -1);
        String scriptName = pbCfg != null ? pbCfg.optString("name", "") : "";
        JSONObject mods = overlayCfg != null ? overlayCfg.optJSONObject("modules") : null;
        String sig = mode + "|" + ckRunning + ckPaused + pbActive + pbPaused + recActive + aiBusy + "|" + clickerCfg.optString("multiMode", "sequence") + "|" + (int) clickerCfg.optDouble("intervalMs", 100) + "|" + clickerCfg.optString("outputMode", "tap") + "|" + markerEnabled + "|" + cfgPointsPx().size() + "|" + scriptName + "|" + cpIdx + "|pf:" + masterPowerOn + brClicker + brMacro + brScripts + "|" + playbackBranchOf(pbCfg) + "|";
        for (Object k : pBodies.keySet()) sig += k + (secCollapsedEffective(String.valueOf(k)) ? "0" : "1");
        if (pStatus != null) { String st = statusText(); if (!st.equals(pStatus.getText())) pStatus.setText(st); }
        if (sig.equals(lastPanelUiSig)) { updateMiniBarUi(); return; }
        lastPanelUiSig = sig;

        styleBtn("mode:mini", "极简", "mini".equals(ovMode()) ? "out" : "dark", true);
        styleBtn("mode:compact", "精简", "compact".equals(ovMode()) ? "out" : "dark", true);
        styleBtn("mode:full", "全部", "full".equals(ovMode()) ? "out" : "dark", true);
        styleBtn("mode:custom", "自定", "custom".equals(ovMode()) ? "out" : "dark", true);
        styleBtn("close", "×", "dark", true);

        for (java.util.Map.Entry<String, View> en : pBodies.entrySet()) {
            String k = en.getKey(); boolean c = secCollapsedEffective(k);
            View b = en.getValue(); int vis = c ? View.GONE : View.VISIBLE; if (b.getVisibility() != vis) b.setVisibility(vis);
            String title = k.equals("ck") ? "连点" : (k.equals("pts") ? ("点位与顺序（" + cfgPointsPx().size() + "）") : (k.equals("pb") ? "录制与回放" : "AI 工具"));
            styleBtn("secHead:" + k, (c ? "▸  " : "▾  ") + title, "dark", true);
        }
        boolean ckBrOk = masterPowerOn && brClicker;
        boolean pbBrOk = masterPowerOn && branchFlagOn(playbackBranchOf(pbCfg));
        styleBtn("ck", ckRunning ? "■ 停止连点" : "▶ 开始连点", ckRunning ? "dan" : "pri", ckRunning || ckBrOk);
        styleBtn("ckPause", ckPaused ? "▶ 继续" : "暂停", "std", ckRunning);
        int curIv = (int) clickerCfg.optDouble("intervalMs", 100);
        int[] ivs = { 50, 100, 200, 500 };
        for (int iv : ivs) styleBtn("iv" + iv, iv + "ms", Math.abs(curIv - iv) < 1 ? "out" : "dark", true);
        String om = clickerCfg.optString("outputMode", "tap");
        styleBtn("ckOut", "输出：" + ("hold".equals(om) ? "长按" : ("double".equals(om) ? "双击" : "轻点")), "std", true);
        styleBtn("ckTry", "试按 1 点", "std", ckBrOk);

        String mm = clickerCfg.optString("multiMode", "sequence");
        styleBtn("addPt", "＋ 加连点点位", "std", true);
        styleBtn("order", mm.equals("sequence") ? "先后点" : "同时点", "out", true);
        styleBtn("ptsInfo", mm.equals("sequence") ? "顺序：1→2→… 轮流" : "同时：每个节拍全点", "plain", true);
        TextView pi = pBtns.get("ptsInfo"); if (pi != null) { pi.setBackgroundColor(Color.TRANSPARENT); pi.setTextColor(C_TEXT2); pi.setTextSize(TypedValue.COMPLEX_UNIT_SP, 11f); }
        styleBtn("marks", "标记：" + (markerEnabled ? "开" : "关"), markerEnabled ? "out" : "dark", true);
        styleBtn("undoPt", "减一点", "std", true);
        styleBtn("clearPt", "清空点", "std", true);

        styleBtn("scPrev", "‹", "std", true);
        styleBtn("scNext", "›", "std", true);
        styleBtn("scCur", scriptName.length() > 0 ? scriptName : "点选脚本（还没有）", "dark", true);
        styleBtn("pb", pbActive ? "■ 停止回放" : "▶ 回放脚本", pbActive ? "dan" : "pri", pbActive || pbBrOk);
        styleBtn("pbPause", pbPaused ? "▶ 继续" : "暂停", "std", pbActive);
        styleBtn("cont", cpIdx >= 0 ? ("接着上次（" + (cpIdx + 1) + "）") : "接着上次", cpIdx >= 0 ? "out" : "dark", masterPowerOn && (brMacro || brScripts));
        styleBtn("origin", "回原页回放", "std", pbBrOk);
        styleBtn("rec", recActive ? "■ 停止并保存" : "● 录制手势", recActive ? "dan" : "std", recActive || (masterPowerOn && brMacro));

        styleBtn("aiScreen", "AI 识别屏幕", "std", true);
        styleBtn("aiMacro", "AI 宏", "std", true);

        styleBtn("uni", "统一触发", "std", masterPowerOn && (ckRunning || pbActive || recActive || brClicker || brMacro));
        styleBtn("estop", "■ 急停", "dan", true);
        styleBtn("open", "打开主界面", "std", true);
        styleBtn("hide", "收起", "std", true);
        updateMiniBarUi();
    }


    void cycleScript(int dir) {
        JSONArray arr = overlayCfg.optJSONArray("scripts");
        if (arr == null || arr.length() == 0) { toast("还没有脚本，点中间去脚本库"); openAppScriptsSection(); return; }
        String curId = overlayCfg.optString("currentScriptId", "");
        int idx = -1;
        for (int i = 0; i < arr.length(); i++) { JSONObject s = arr.optJSONObject(i); if (s != null && curId.equals(s.optString("id", ""))) { idx = i; break; } }
        int nxt = idx < 0 ? (dir >= 0 ? 0 : arr.length() - 1) : ((idx + dir) % arr.length() + arr.length()) % arr.length();
        selectOverlayScript(arr.optJSONObject(nxt));
    }

    void selectOverlayScript(JSONObject s) {
        if (s == null) return;
        try {
            JSONObject c = new JSONObject();
            c.put("name", s.optString("name", "未命名"));
            c.put("events", s.optJSONArray("events") != null ? s.optJSONArray("events") : new JSONArray());
            c.put("speed", overlayCfg.optDouble("pbSpeed", 1)); c.put("loops", overlayCfg.optInt("pbLoops", 1)); c.put("loopForever", overlayCfg.optBoolean("pbLoopForever", false));
            c.put("gapMs", overlayCfg.optLong("pbGap", 0)); c.put("trimStart", false);
            String tApp = s.optString("targetApp", "");
            c.put("targetApp", tApp); c.put("returnToApp", overlayCfg.optBoolean("returnToApp", true)); c.put("branch", "macro");
            pbCfg = c;
            overlayCfg.put("currentScriptId", s.optString("id", ""));
            lastOverlayCfgRaw = overlayCfg.toString();
            if (prefs != null) prefs.edit().putString("overlay_cfg", lastOverlayCfgRaw).apply();
            JSONObject o = new JSONObject(); o.put("id", s.optString("id", "")); postOverlayCmd("selectScript", o);
            sendState();
        } catch (Exception e) {}
    }

    void showScriptListOverlay() {
        removeView(scriptListView); scriptListView = null;
        refreshMetrics();
        JSONArray arr = overlayCfg.optJSONArray("scripts");
        FrameLayout backdrop = new FrameLayout(this);
        backdrop.setBackgroundColor(Color.parseColor("#88000000"));
        LinearLayout card = new LinearLayout(this); card.setOrientation(LinearLayout.VERTICAL); card.setClickable(true);
        card.setBackground(makeBg(Color.parseColor("#FA1B1E20"), C_LINE, 14f)); card.setPadding(dp(12), dp(12), dp(12), dp(12));
        LinearLayout hr = row();
        TextView t = new TextView(this); t.setText("选择要回放的脚本"); t.setTextColor(C_TEXT); t.setTextSize(TypedValue.COMPLEX_UNIT_SP, 14f); t.setTypeface(Typeface.DEFAULT_BOLD);
        hr.addView(t, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f));
        TextView closeB = makeBtn("关闭", C_CARD2, C_TEXT, 0); hr.addView(closeB, new LinearLayout.LayoutParams(dp(60), ViewGroup.LayoutParams.WRAP_CONTENT));
        card.addView(hr);
        closeB.setOnClickListener(new View.OnClickListener() { @Override public void onClick(View v) { closeScriptListSmooth(); } });
        backdrop.setOnClickListener(new View.OnClickListener() { @Override public void onClick(View v) { closeScriptListSmooth(); } });

        android.widget.ScrollView sv = new android.widget.ScrollView(this);
        LinearLayout list = new LinearLayout(this); list.setOrientation(LinearLayout.VERTICAL);
        if (arr != null && arr.length() > 0) {
            for (int i = 0; i < Math.min(arr.length(), 60); i++) {
                final JSONObject s = arr.optJSONObject(i); if (s == null) continue;
                int cnt = s.optJSONArray("events") != null ? s.optJSONArray("events").length() : 0;
                TextView b = makeBtn(s.optString("name", "未命名") + "  ·  " + cnt + " 条", C_CARD2, C_TEXT, 0); b.setGravity(Gravity.CENTER_VERTICAL | Gravity.LEFT); b.setPadding(dp(10), dp(8), dp(10), dp(8));
                b.setOnClickListener(new View.OnClickListener() { @Override public void onClick(View v) { selectOverlayScript(s); closeScriptListSmooth(); toast("已选脚本，点「回放脚本」开始"); } });
                list.addView(b, rowLp(1));
            }
        } else {
            TextView empty = new TextView(this); empty.setText("还没有脚本，去脚本库录制或让 AI 生成"); empty.setTextColor(C_TEXT2); empty.setPadding(0, dp(12), 0, dp(12)); list.addView(empty);
        }
        TextView libB = makeBtn("打开脚本库", C_CARD2, C_ACCENT, 0);
        libB.setOnClickListener(new View.OnClickListener() { @Override public void onClick(View v) { closeScriptListSmooth(); openAppScriptsSection(); } });
        list.addView(libB, rowLp(1));
        sv.addView(list);
        LinearLayout.LayoutParams svLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f);
        card.addView(sv, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, Math.min(dp(380), Math.round(screenH * 0.52f))));
        card.setOnClickListener(new View.OnClickListener() { @Override public void onClick(View v) {} });
        FrameLayout.LayoutParams cLp = new FrameLayout.LayoutParams(Math.min(screenW - dp(32), dp(330)), ViewGroup.LayoutParams.WRAP_CONTENT); cLp.gravity = Gravity.CENTER;
        backdrop.addView(card, cLp);
        scriptListView = backdrop;
        try { wm.addView(backdrop, lpFull()); animateModalCardIn(backdrop, card); } catch (Exception e) { scriptListView = null; }
    }

    void openAppSettingsSection() {
        postOverlayCmd("openSettings", null); bringMainFront();
    }
    void openAppScriptsSection() {
        postOverlayCmd("openScripts", null); bringMainFront();
    }

    String statusText() {
        if (pbStatusExtra != null && pbStatusExtra.length() > 0) return pbStatusExtra;
        if (aiBusy) return aiStatusText != null && aiStatusText.length() > 0 ? aiStatusText : "AI 正在识别与生成…";
        if (recActive) return "录制中 · " + recCount + " 条";
        if (pbActive) return (pbPaused ? "回放已暂停 · " : "回放中 · ") + pbName + " (" + pbIdx + "/" + pbTotal + ")";
        if (ckRunning) return (ckPaused ? "连点已暂停 · " : "连点中 · ") + ckCount + " 次";
        if (aiStatusText != null && aiStatusText.length() > 0) return aiStatusText;
        return "就绪 · 点 ▶ 连点或展开功能";
    }

    // ======================= 状态同步（原地更新 UI，绝不销毁面板 View） =======================
    public String stateJson() {
        JSONObject o = new JSONObject();
        try {
            o.put("seq", stateSeq);
            o.put("accessibility", true);
            JSONObject c = new JSONObject();
            c.put("running", ckRunning); c.put("paused", ckPaused); c.put("count", ckCount); c.put("elapsedMs", currentClickerElapsed());
            o.put("clicker", c);
            JSONObject p = new JSONObject();
            p.put("active", pbActive); p.put("paused", pbPaused); p.put("idx", pbIdx); p.put("total", pbTotal); p.put("loop", pbLoop); p.put("name", pbName); p.put("branch", playbackBranchOf(pbCfg));
            o.put("playback", p);
            JSONObject r = new JSONObject(); r.put("active", recActive); r.put("count", recCount); o.put("recording", r);
            o.put("ball", ballEnabled);
            if (pbCheckpoint != null) o.put("checkpoint", pbCheckpoint);
            o.put("multiMode", clickerCfg.optString("multiMode", "sequence"));
        } catch (Exception e) {}
        return o.toString();
    }

    void emitStateOnly() {
        if (handler == null) return;
        stateSeq++; JSONObject o; try { o = new JSONObject(stateJson()); } catch (Exception e) { o = new JSONObject(); }
        MainActivity.postEvent("state", o);
    }

    void sendState() {
        if (handler == null) return;
        stateSeq++;
        updatePanelUi();
        JSONObject o; try { o = new JSONObject(stateJson()); } catch (Exception e) { o = new JSONObject(); }
        MainActivity.postEvent("state", o);
    }

    public static boolean isServiceEnabled(android.content.Context ctx) {
        try {
            String v = Settings.Secure.getString(ctx.getContentResolver(), Settings.Secure.ENABLED_ACCESSIBILITY_SERVICES);
            if (v == null || v.length() == 0) return false;
            ComponentName cn = new ComponentName(ctx, HuXuhAccessibilityService.class);
            String f1 = cn.flattenToString(), f2 = cn.flattenToShortString();
            for (String part : v.split(":")) if (part.equals(f1) || part.equals(f2)) return true;
            return false;
        } catch (Exception e) { return false; }
    }


    // ======================= 屏幕识别 + AI 悬浮窗 + 硬件键捕获 =======================
    Bitmap loadPhoto() {
        try {
            java.io.InputStream is = getAssets().open("www/assets/logo.jpg");
            Bitmap b = BitmapFactory.decodeStream(is);
            is.close();
            return b;
        } catch (Exception e) { return null; }
    }

    Bitmap roundBitmap(Bitmap src) {
        if (src == null) return null;
        int side = Math.min(src.getWidth(), src.getHeight());
        Bitmap sq = Bitmap.createBitmap(src, (src.getWidth() - side) / 2, (src.getHeight() - side) / 2, side, side);
        Bitmap out = Bitmap.createBitmap(side, side, Bitmap.Config.ARGB_8888);
        Canvas c = new Canvas(out);
        Paint p = new Paint(Paint.ANTI_ALIAS_FLAG);
        Path path = new Path();
        path.addOval(new RectF(0, 0, side, side), Path.Direction.CW);
        c.clipPath(path);
        c.drawBitmap(sq, 0, 0, p);
        return out;
    }

    String foregroundApp() {
        try {
            android.app.ActivityManager am = (android.app.ActivityManager) getSystemService(ACTIVITY_SERVICE);
            if (am != null) {
                List<android.app.ActivityManager.RunningTaskInfo> tasks = am.getRunningTasks(5);
                if (tasks != null) {
                    for (android.app.ActivityManager.RunningTaskInfo t : tasks) {
                        if (t.topActivity != null) {
                            String pkg = t.topActivity.getPackageName();
                            if (pkg != null && !pkg.equals(getPackageName()) && pkg.length() > 0) return pkg;
                        }
                    }
                    if (!tasks.isEmpty() && tasks.get(0).topActivity != null) return String.valueOf(tasks.get(0).topActivity.getPackageName());
                }
            }
        } catch (Exception e) {}
        try {
            AccessibilityNodeInfo root = getRootInActiveWindow();
            if (root != null && root.getPackageName() != null) return root.getPackageName().toString();
        } catch (Exception e) {}
        return "";
    }

    interface ScreenCallback { void onResult(String app, String text, String image); }

    String screenText() {
        StringBuilder sb = new StringBuilder();
        try {
            AccessibilityNodeInfo root = getRootInActiveWindow();
            if (root != null) { refreshMetrics(); collectText(root, sb, 0); }
        } catch (Exception e) {}
        return sb.toString().trim();
    }

    String fmt2(float v) { return String.format(java.util.Locale.US, "%.2f", Math.max(0f, Math.min(1f, v))); }

    void collectText(AccessibilityNodeInfo node, StringBuilder sb, int depth) {
        if (node == null || depth > 14 || sb.length() > 2800) return;
        try {
            CharSequence txt = node.getText();
            CharSequence desc = node.getContentDescription();
            String s = (txt != null && txt.length() > 0) ? txt.toString().trim() : ((desc != null && desc.length() > 0) ? desc.toString().trim() : "");
            if (s.length() > 0 && s.length() < 120) {
                Rect b = new Rect();
                node.getBoundsInScreen(b);
                if (b.width() > 4 && b.height() > 4 && screenW > 0 && screenH > 0) {
                    String x1 = fmt2((float) b.left / screenW), y1 = fmt2((float) b.top / screenH);
                    String x2 = fmt2((float) b.right / screenW), y2 = fmt2((float) b.bottom / screenH);
                    String cx = fmt2(((float) (b.left + b.right) / 2f) / screenW);
                    String cy = fmt2(((float) (b.top + b.bottom) / 2f) / screenH);
                    String line = (node.isClickable() ? "[可点击] " : "") + s + " [" + x1 + "," + y1 + "-" + x2 + "," + y2 + "] center=(" + cx + "," + cy + ")";
                    if (sb.indexOf(line) < 0) sb.append(line).append('\n');
                }
            }
            for (int i = 0; i < node.getChildCount() && sb.length() < 2800; i++) collectText(node.getChild(i), sb, depth + 1);
        } catch (Exception e) {}
    }

    public String screenInfoJson() {
        JSONObject o = new JSONObject();
        try { o.put("app", foregroundApp()); o.put("text", screenText()); } catch (Exception e) {}
        return o.toString();
    }

    public void captureScreen() {
        captureScreenWithCallback(new ScreenCallback() {
            @Override public void onResult(String app, String text, String image) { postScreen(app, text, image); }
        });
    }

    void captureScreenWithCallback(final ScreenCallback cb) {
        final String app = foregroundApp(), text = screenText();
        if (Build.VERSION.SDK_INT < 30) {
            if (cb != null) cb.onResult(app, text, null);
            return;
        }
        try {
            final Handler mainH = handler != null ? handler : new Handler(Looper.getMainLooper());
            takeScreenshot(Display.DEFAULT_DISPLAY, new java.util.concurrent.Executor() {
                @Override public void execute(Runnable command) { mainH.post(command); }
            }, new TakeScreenshotCallback() {
                @Override public void onSuccess(ScreenshotResult result) {
                    HardwareBuffer hb = null;
                    Bitmap hwBmp = null, swBmp = null, small = null;
                    try {
                        hb = result.getHardwareBuffer();
                        hwBmp = Bitmap.wrapHardwareBuffer(hb, result.getColorSpace());
                        if (hwBmp == null) { if (cb != null) cb.onResult(app, text, null); return; }
                        swBmp = hwBmp.copy(Bitmap.Config.ARGB_8888, false);
                        if (swBmp == null) { if (cb != null) cb.onResult(app, text, null); return; }
                        int max = 1280;
                        float sc = Math.min(1f, max / (float) Math.max(swBmp.getWidth(), swBmp.getHeight()));
                        small = Bitmap.createScaledBitmap(swBmp, Math.max(1, Math.round(swBmp.getWidth() * sc)), Math.max(1, Math.round(swBmp.getHeight() * sc)), true);
                        ByteArrayOutputStream bos = new ByteArrayOutputStream();
                        small.compress(Bitmap.CompressFormat.JPEG, 72, bos);
                        String dataUrl = "data:image/jpeg;base64," + Base64.encodeToString(bos.toByteArray(), Base64.NO_WRAP);
                        if (cb != null) cb.onResult(app, text, dataUrl);
                    } catch (Exception e) {
                        if (cb != null) cb.onResult(app, text, null);
                    } finally {
                        try { if (small != null && small != swBmp) small.recycle(); } catch (Exception e) {}
                        try { if (swBmp != null) swBmp.recycle(); } catch (Exception e) {}
                        try { if (hwBmp != null) hwBmp.recycle(); } catch (Exception e) {}
                        try { if (hb != null) hb.close(); } catch (Exception e) {}
                    }
                }
                @Override public void onFailure(int errorCode) { if (cb != null) cb.onResult(app, text, null); }
            });
        } catch (Exception e) { if (cb != null) cb.onResult(app, text, null); }
    }

    void postScreen(String app, String text, String image) {
        JSONObject o = new JSONObject();
        try { o.put("app", app); o.put("text", text); if (image != null) o.put("image", image); } catch (Exception e) {}
        MainActivity.postEvent("screen", o);
    }

    void bringMainFront() {
        if (MainActivity.instance != null) MainActivity.instance.bringToFront();
        else {
            Intent i = new Intent(HuXuhAccessibilityService.this, MainActivity.class);
            i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            try { startActivity(i); } catch (Exception e) {}
        }
    }

    void triggerFloatAiScreen() {
        panelOpen = false; removeView(panelView); panelView = null;
        if (handler == null) return;
        setAiStatus(true, "AI 正在识别屏幕…");
        handler.postDelayed(new Runnable() { @Override public void run() {
            captureScreenWithCallback(new ScreenCallback() {
                @Override public void onResult(String app, String text, String image) {
                    JSONObject o = new JSONObject();
                    try { o.put("app", app); o.put("text", text); if (image != null) o.put("image", image); } catch (Exception e) {}
                    MainActivity.postEvent("floatAiScreen", o);
                    setAiStatus(false, "");
                    bringMainFront();
                }
            });
        } }, 160);
    }

    void triggerFloatAiMacro() {
        panelOpen = false; removeView(panelView); panelView = null;
        if (handler == null) return;
        handler.postDelayed(new Runnable() { @Override public void run() {
            captureScreenWithCallback(new ScreenCallback() {
                @Override public void onResult(String app, String text, String image) {
                    showAiPromptOverlay(app, text, image);
                }
            });
        } }, 160);
    }

    void showAiPromptOverlay(final String app, final String tree, final String image) {
        removeView(aiPromptView); aiPromptView = null;
        refreshMetrics();
        FrameLayout backdrop = new FrameLayout(this);
        backdrop.setBackgroundColor(Color.parseColor("#88000000"));
        LinearLayout card = new LinearLayout(this);
        card.setOrientation(LinearLayout.VERTICAL); card.setClickable(true);
        card.setBackground(makeBg(Color.parseColor("#F51B1E20"), C_LINE, 14f));
        card.setPadding(dp(14), dp(14), dp(14), dp(14));
        TextView title = new TextView(this);
        title.setText("AI 宏 · 悬浮生成"); title.setTextColor(C_TEXT); title.setTextSize(TypedValue.COMPLEX_UNIT_SP, 14f); title.setTypeface(Typeface.DEFAULT_BOLD);
        card.addView(title);
        final boolean hasScreen = (image != null && image.length() > 0) || (tree != null && tree.length() > 0);
        TextView sub = new TextView(this);
        sub.setText(image != null ? ("已抓取当前屏幕截图" + (app != null && app.length() > 0 ? " · " + app : "")) : (tree != null && tree.length() > 0 ? "已读取界面元素文字树" : "未抓取到屏幕，将按文字描述生成"));
        sub.setTextColor(C_TEXT2); sub.setTextSize(TypedValue.COMPLEX_UNIT_SP, 11.5f); sub.setPadding(0, dp(4), 0, dp(10));
        card.addView(sub);
        final EditText input = new EditText(this);
        input.setHint("例如：点一下开始按钮，再向上滑两次");
        input.setHintTextColor(Color.parseColor("#6F7575"));
        input.setTextColor(C_TEXT); input.setTextSize(TypedValue.COMPLEX_UNIT_SP, 14f);
        input.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_MULTI_LINE);
        input.setMinLines(2); input.setMaxLines(4); input.setGravity(Gravity.TOP | Gravity.START);
        input.setPadding(dp(10), dp(10), dp(10), dp(10));
        input.setBackground(makeBg(Color.parseColor("#101214"), C_LINE, 6f));
        card.addView(input, new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        final boolean[] sendWithScreen = new boolean[] { hasScreen };
        final TextView scrToggle = makeBtn(hasScreen ? "附带当前屏幕：开" : "附带当前屏幕：关", C_CARD2, hasScreen ? C_ACCENT : C_TEXT2, 0);
        LinearLayout.LayoutParams tLp = new LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        tLp.setMargins(0, dp(8), 0, dp(8));
        scrToggle.setOnClickListener(new View.OnClickListener() { @Override public void onClick(View v) {
            sendWithScreen[0] = !sendWithScreen[0];
            scrToggle.setText(sendWithScreen[0] ? "附带当前屏幕：开" : "附带当前屏幕：关");
            scrToggle.setTextColor(sendWithScreen[0] ? C_ACCENT : C_TEXT2);
        } });
        card.addView(scrToggle, tLp);
        LinearLayout actions = row();
        TextView cancelBtn = makeBtn("取消", C_CARD2, C_TEXT, 0);
        TextView goBtn = makeBtn("生成脚本", C_ACCENT, C_ON_ACCENT, 0);
        cancelBtn.setOnClickListener(new View.OnClickListener() { @Override public void onClick(View v) { closeAiPromptSmooth(); } });
        goBtn.setOnClickListener(new View.OnClickListener() { @Override public void onClick(View v) {
            String txt = input.getText() != null ? input.getText().toString().trim() : "";
            if (txt.length() == 0) { toast("先输入要做的操作"); return; }
            closeAiPromptSmooth();
            setAiStatus(true, "AI 正在生成脚本…");
            JSONObject o = new JSONObject();
            try {
                o.put("text", txt); o.put("withScreen", sendWithScreen[0]);
                o.put("app", app == null ? "" : app); o.put("tree", tree == null ? "" : tree);
                if (image != null) o.put("image", image);
            } catch (Exception e) {}
            MainActivity.postEvent("floatAiMacro", o);
        } });
        actions.addView(cancelBtn, rowLp(1)); actions.addView(goBtn, rowLp(1));
        card.addView(actions);
        FrameLayout.LayoutParams cardLp = new FrameLayout.LayoutParams(Math.min(screenW - dp(32), dp(340)), ViewGroup.LayoutParams.WRAP_CONTENT);
        cardLp.gravity = Gravity.CENTER_HORIZONTAL | Gravity.TOP;
        cardLp.setMargins(dp(16), dp(96), dp(16), 0);
        backdrop.addView(card, cardLp);
        backdrop.setOnClickListener(new View.OnClickListener() { @Override public void onClick(View v) { closeAiPromptSmooth(); } });
        WindowManager.LayoutParams p = new WindowManager.LayoutParams(
                WindowManager.LayoutParams.MATCH_PARENT, WindowManager.LayoutParams.MATCH_PARENT,
                WindowManager.LayoutParams.TYPE_ACCESSIBILITY_OVERLAY,
                WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN,
                PixelFormat.TRANSLUCENT);
        p.gravity = Gravity.TOP | Gravity.START;
        p.softInputMode = WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE | WindowManager.LayoutParams.SOFT_INPUT_STATE_VISIBLE;
        aiPromptView = backdrop;
        try { wm.addView(backdrop, p); input.requestFocus(); animateModalCardIn(backdrop, card); } catch (Exception e) { aiPromptView = null; bringMainFront(); }
    }

    public void setAiStatus(final boolean busy, final String label) {
        aiBusy = busy;
        aiStatusText = label == null ? "" : label;
        if (handler != null) handler.post(new Runnable() { @Override public void run() { updatePanelUi(); updateMiniBarUi(); } });
    }

    public void notifyAiResult(final String msg, final boolean ok) {
        aiBusy = false;
        aiStatusText = msg == null ? "" : msg;
        if (handler != null) handler.post(new Runnable() { @Override public void run() {
            toast(msg);
            if (ballEnabled && panelView == null && !"mini".equals(ovMode())) {
                panelOpen = true;
                int pw = panelWidth();
                int x = panelX >= 0 ? panelX : dp(16), y = panelY >= 0 ? panelY : Math.max(dp(40), Math.min(ballY, screenH / 2));
                showPanelAt(x, y);
            } else { updatePanelUi(); updateMiniBarUi(); }
        } });
    }

    public void stopAll() {
        if (handler == null) return;
        handler.post(new Runnable() { @Override public void run() {
            stopClickerInternal(false);
            stopPlaybackInternal(false, false);
            if (recActive) stopRecordInternal(false);
            removeView(pickerView); pickerView = null;
            removeView(aiPromptView); aiPromptView = null;
            removeView(scriptListView); scriptListView = null;
            refreshMarkers();
            sendState();
        } });
    }

    @Override
    public boolean onKeyEvent(android.view.KeyEvent event) {
        try {
            int action = event.getAction();
            if (action == android.view.KeyEvent.ACTION_DOWN || action == android.view.KeyEvent.ACTION_UP) {
                String key = keyName(event.getKeyCode());
                JSONObject o = new JSONObject(); o.put("key", key); o.put("down", action == android.view.KeyEvent.ACTION_DOWN);
                MainActivity.postEvent("key", o);
            }
        } catch (Exception e) {}
        return false;
    }

    String keyName(int code) {
        switch (code) {
            case android.view.KeyEvent.KEYCODE_VOLUME_UP: return "VOLUME_UP";
            case android.view.KeyEvent.KEYCODE_VOLUME_DOWN: return "VOLUME_DOWN";
            case android.view.KeyEvent.KEYCODE_VOLUME_MUTE: return "VOLUME_MUTE";
            case android.view.KeyEvent.KEYCODE_CAMERA: return "CAMERA";
            case android.view.KeyEvent.KEYCODE_HEADSETHOOK: return "HEADSETHOOK";
            case android.view.KeyEvent.KEYCODE_BACK: return "BACK";
            case android.view.KeyEvent.KEYCODE_HOME: return "HOME";
            default: return android.view.KeyEvent.keyCodeToString(code);
        }
    }
}

