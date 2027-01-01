package com.huxuh.macro;

import android.app.Activity;
import android.content.Intent;
import android.graphics.Color;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.VibrationEffect;
import android.os.Vibrator;
import android.util.DisplayMetrics;
import android.view.View;
import android.view.Window;
import android.view.WindowInsetsController;
import android.webkit.JavascriptInterface;
import android.webkit.WebChromeClient;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Toast;

import org.json.JSONObject;

import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;

/** huXuh's Macro 手机版 · Android 原生壳：WebView 承载移动端界面，Bridge 暴露无障碍/悬浮窗能力。 */
public class MainActivity extends Activity {
    static MainActivity instance;
    static WebView webView;
    WebView wv;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        instance = this;
        Window win = getWindow();
        if (Build.VERSION.SDK_INT >= 21) {
            win.setStatusBarColor(Color.parseColor("#141618"));
            win.setNavigationBarColor(Color.parseColor("#141618"));
        }
        applyDarkSystemBars();
        wv = new WebView(this);
        webView = wv;
        wv.setBackgroundColor(Color.parseColor("#141618"));
        wv.setVerticalScrollBarEnabled(false);
        wv.setHorizontalScrollBarEnabled(false);
        wv.setOverScrollMode(View.OVER_SCROLL_NEVER);
        WebSettings s = wv.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setDatabaseEnabled(true);
        s.setAllowFileAccess(true);
        s.setAllowContentAccess(true);
        s.setAllowFileAccessFromFileURLs(true);
        s.setAllowUniversalAccessFromFileURLs(true);
        s.setSupportZoom(false);
        s.setBuiltInZoomControls(false);
        s.setTextZoom(100);
        s.setMediaPlaybackRequiresUserGesture(false);
        s.setCacheMode(WebSettings.LOAD_DEFAULT);
        wv.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, String url) {
                if (url != null && url.startsWith("file:///android_asset/")) return false;
                try { startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(url))); } catch (Exception e) {}
                return true;
            }
        });
        wv.setWebChromeClient(new WebChromeClient());
        wv.addJavascriptInterface(new Bridge(), "HXBridge");
        setContentView(wv);
        wv.loadUrl("file:///android_asset/www/index.html");
    }

    // 状态栏与底部导航栏统一深色底 + 浅色图标，避免深色启动页上出现黑色时间/图标
    void applyDarkSystemBars() {
        Window win = getWindow();
        View decor = win.getDecorView();
        int vis = decor.getSystemUiVisibility();
        vis &= ~View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR;
        if (Build.VERSION.SDK_INT >= 26) vis &= ~View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR;
        decor.setSystemUiVisibility(vis);
        if (Build.VERSION.SDK_INT >= 30) {
            WindowInsetsController c = win.getInsetsController();
            if (c != null) c.setSystemBarsAppearance(0, WindowInsetsController.APPEARANCE_LIGHT_STATUS_BARS | WindowInsetsController.APPEARANCE_LIGHT_NAVIGATION_BARS);
        }
    }

    @Override
    protected void onResume() {
        super.onResume();
        applyDarkSystemBars();
        if (wv != null) wv.onResume();
        postEvent("resume", new JSONObject());
    }

    @Override
    protected void onPause() {
        // 故意不调用 wv.onPause()：切去别的 App 使用悬浮窗时，AI 宏请求与回放状态仍需在 WebView 里继续执行
        super.onPause();
    }

    @Override
    protected void onDestroy() {
        if (instance == this) instance = null;
        if (webView == wv) webView = null;
        super.onDestroy();
    }

    static void postEvent(final String type, final JSONObject data) {
        final WebView w = webView;
        if (w == null) return;
        final String js = "window.HXBridgeEvent&&window.HXBridgeEvent(" + JSONObject.quote(type) + "," + (data == null ? "{}" : data.toString()) + ");";
        w.post(new Runnable() {
            @Override public void run() {
                try { w.evaluateJavascript(js, null); } catch (Exception e) {}
            }
        });
    }

    // 系统设置里已授权、但服务刚启动尚未绑定时：最多等 3 秒自动执行，绝不误跳系统设置页
    void runWhenServiceReady(final Runnable task) {
        final HuXuhAccessibilityService s0 = HuXuhAccessibilityService.get();
        if (s0 != null) { task.run(); return; }
        final Handler h = new Handler(Looper.getMainLooper());
        Toast.makeText(this, "无障碍服务连接中，请稍候…", Toast.LENGTH_SHORT).show();
        final int[] tries = { 0 };
        final Runnable retry = new Runnable() {
            @Override public void run() {
                HuXuhAccessibilityService s = HuXuhAccessibilityService.get();
                if (s != null) { task.run(); return; }
                tries[0]++;
                if (tries[0] < 12) h.postDelayed(this, 250);
                else Toast.makeText(MainActivity.this, "无障碍服务尚未连接，请到设置里重新开关一次或重启手机", Toast.LENGTH_LONG).show();
            }
        };
        h.postDelayed(retry, 250);
    }

    void bringToFront() {
        try {
            Intent i = new Intent(this, MainActivity.class);
            i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_REORDER_TO_FRONT | Intent.FLAG_ACTIVITY_SINGLE_TOP);
            startActivity(i);
        } catch (Exception e) {}
    }

    class Bridge {
        @JavascriptInterface
        public String info() {
            JSONObject o = new JSONObject();
            try {
                o.put("native", true);
                o.put("sdk", Build.VERSION.SDK_INT);
                o.put("model", Build.MODEL);
                o.put("manufacturer", Build.MANUFACTURER);
                o.put("accessibility", HuXuhAccessibilityService.isReady());
            } catch (Exception e) {}
            return o.toString();
        }

        @JavascriptInterface
        public String getState() {
            HuXuhAccessibilityService svc = HuXuhAccessibilityService.get();
            if (svc == null) {
                try { JSONObject o = new JSONObject(); o.put("accessibility", false); return o.toString(); } catch (Exception e) { return "{}"; }
            }
            return svc.stateJson();
        }

        @JavascriptInterface
        public boolean isAccessibilityEnabled() { return HuXuhAccessibilityService.isServiceEnabled(MainActivity.this); }

        @JavascriptInterface
        public void openAccessibilitySettings() {
            MainActivity.this.runOnUiThread(new Runnable() { @Override public void run() {
                try {
                    Intent i = new Intent(android.provider.Settings.ACTION_ACCESSIBILITY_SETTINGS);
                    i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                    startActivity(i);
                    Toast.makeText(MainActivity.this, "请在无障碍列表里开启「huXuh's Macro」", Toast.LENGTH_LONG).show();
                } catch (Exception e) {}
            }});
        }

        @JavascriptInterface
        public void startClicker(final String json) { MainActivity.this.runOnUiThread(new Runnable() { @Override public void run() { runWhenServiceReady(new Runnable() { @Override public void run() { HuXuhAccessibilityService svc = HuXuhAccessibilityService.get(); if (svc != null) svc.startClicker(json); } }); } }); }

        @JavascriptInterface
        public void pauseClicker() { HuXuhAccessibilityService svc = HuXuhAccessibilityService.get(); if (svc != null) svc.pauseClicker(); }

        @JavascriptInterface
        public void resumeClicker() { HuXuhAccessibilityService svc = HuXuhAccessibilityService.get(); if (svc != null) svc.resumeClicker(); }

        @JavascriptInterface
        public void stopClicker() { HuXuhAccessibilityService svc = HuXuhAccessibilityService.get(); if (svc != null) svc.stopClicker(); }

        @JavascriptInterface
        public void setClickerConfig(String json) { HuXuhAccessibilityService svc = HuXuhAccessibilityService.get(); if (svc != null) svc.setClickerConfig(json); }

        @JavascriptInterface
        public void pickPoint(final String json) { MainActivity.this.runOnUiThread(new Runnable() { @Override public void run() { runWhenServiceReady(new Runnable() { @Override public void run() { HuXuhAccessibilityService svc = HuXuhAccessibilityService.get(); if (svc != null) svc.pickPoint(json); } }); } }); }


        @JavascriptInterface
        public String viewportToScreen(final float x, final float y) {
            final JSONObject out = new JSONObject();
            final CountDownLatch latch = new CountDownLatch(1);
            MainActivity.this.runOnUiThread(new Runnable() { @Override public void run() {
                try {
                    int[] loc = new int[2];
                    wv.getLocationOnScreen(loc);
                    float d = getResources().getDisplayMetrics().density;
                    out.put("x", loc[0] + x * d);
                    out.put("y", loc[1] + y * d);
                } catch (Exception e) {}
                latch.countDown();
            }});
            try { latch.await(800, TimeUnit.MILLISECONDS); } catch (Exception e) {}
            return out.toString();
        }

        @JavascriptInterface
        public String screenToViewport(final float sx, final float sy) {
            final JSONObject out = new JSONObject();
            final CountDownLatch latch = new CountDownLatch(1);
            MainActivity.this.runOnUiThread(new Runnable() { @Override public void run() {
                try {
                    int[] loc = new int[2];
                    wv.getLocationOnScreen(loc);
                    float d = getResources().getDisplayMetrics().density;
                    out.put("x", sx / d - loc[0] / d);
                    out.put("y", sy / d - loc[1] / d);
                } catch (Exception e) {}
                latch.countDown();
            }});
            try { latch.await(800, TimeUnit.MILLISECONDS); } catch (Exception e) {}
            return out.toString();
        }

        @JavascriptInterface
        public String screenSize() {
            JSONObject o = new JSONObject();
            try {
                DisplayMetrics dm = new DisplayMetrics();
                getWindowManager().getDefaultDisplay().getRealMetrics(dm);
                o.put("w", dm.widthPixels); o.put("h", dm.heightPixels); o.put("density", dm.density);
            } catch (Exception e) {}
            return o.toString();
        }

        @JavascriptInterface
        public void startRecord() { MainActivity.this.runOnUiThread(new Runnable() { @Override public void run() { runWhenServiceReady(new Runnable() { @Override public void run() { HuXuhAccessibilityService svc = HuXuhAccessibilityService.get(); if (svc != null) svc.startRecord(); } }); } }); }

        @JavascriptInterface
        public void stopRecord(boolean save) { HuXuhAccessibilityService svc = HuXuhAccessibilityService.get(); if (svc != null) svc.stopRecord(save); }

        @JavascriptInterface
        public void stopRecordSilent(boolean save) { HuXuhAccessibilityService svc = HuXuhAccessibilityService.get(); if (svc != null) svc.stopRecordSilent(save); }

        @JavascriptInterface
        public void setPlaybackScript(String json) { HuXuhAccessibilityService svc = HuXuhAccessibilityService.get(); if (svc != null) svc.setPlaybackScript(json); }

        @JavascriptInterface
        public void startPlayback(final String json) { MainActivity.this.runOnUiThread(new Runnable() { @Override public void run() { runWhenServiceReady(new Runnable() { @Override public void run() { HuXuhAccessibilityService svc = HuXuhAccessibilityService.get(); if (svc != null) svc.startPlayback(json); } }); } }); }

        @JavascriptInterface
        public void pausePlayback() { HuXuhAccessibilityService svc = HuXuhAccessibilityService.get(); if (svc != null) svc.pausePlayback(); }

        @JavascriptInterface
        public void resumePlayback() { HuXuhAccessibilityService svc = HuXuhAccessibilityService.get(); if (svc != null) svc.resumePlayback(); }

        @JavascriptInterface
        public void stopPlayback() { HuXuhAccessibilityService svc = HuXuhAccessibilityService.get(); if (svc != null) svc.stopPlayback(); }

        @JavascriptInterface
        public void stopAll() { HuXuhAccessibilityService svc = HuXuhAccessibilityService.get(); if (svc != null) svc.stopAll(); }

        @JavascriptInterface
        public void estop() { HuXuhAccessibilityService svc = HuXuhAccessibilityService.get(); if (svc != null) svc.stopAll(); }

        @JavascriptInterface
        public void captureScreen() { HuXuhAccessibilityService svc = HuXuhAccessibilityService.get(); if (svc != null) svc.captureScreen(); }

        @JavascriptInterface
        public void setAiStatus(boolean busy, String label) { HuXuhAccessibilityService svc = HuXuhAccessibilityService.get(); if (svc != null) svc.setAiStatus(busy, label); }

        @JavascriptInterface
        public void notifyAiResult(String msg, boolean ok) { HuXuhAccessibilityService svc = HuXuhAccessibilityService.get(); if (svc != null) svc.notifyAiResult(msg, ok); }

        @JavascriptInterface
        public String screenInfo() { HuXuhAccessibilityService svc = HuXuhAccessibilityService.get(); return svc != null ? svc.screenInfoJson() : "{}"; }

        @JavascriptInterface
        public String foregroundApp() { HuXuhAccessibilityService svc = HuXuhAccessibilityService.get(); if (svc == null) return ""; try { return new JSONObject().put("app", svc.foregroundApp()).toString(); } catch (Exception e) { return ""; } }

        @JavascriptInterface
        public void setBallEnabled(boolean on) { HuXuhAccessibilityService svc = HuXuhAccessibilityService.get(); if (svc != null) svc.setBallEnabled(on); }

        @JavascriptInterface
        public boolean isBallEnabled() { HuXuhAccessibilityService svc = HuXuhAccessibilityService.get(); return svc != null && svc.isBallEnabled(); }

        @JavascriptInterface
        public void vibrate(int ms) {
            try {
                Vibrator v = (Vibrator) getSystemService(VIBRATOR_SERVICE);
                if (v == null) return;
                if (Build.VERSION.SDK_INT >= 26) v.vibrate(VibrationEffect.createOneShot(Math.max(1, Math.min(80, ms)), VibrationEffect.DEFAULT_AMPLITUDE));
                else v.vibrate(Math.max(1, Math.min(80, ms)));
            } catch (Exception e) {}
        }

        @JavascriptInterface
        public void toast(final String msg) { MainActivity.this.runOnUiThread(new Runnable() { @Override public void run() { try { Toast.makeText(MainActivity.this, msg, Toast.LENGTH_SHORT).show(); } catch (Exception e) {} } }); }

        @JavascriptInterface
        public void openApp() { MainActivity.this.runOnUiThread(new Runnable() { @Override public void run() { bringToFront(); } }); }

        @JavascriptInterface
        public void setKeepScreenOn(final boolean on) { MainActivity.this.runOnUiThread(new Runnable() { @Override public void run() { try { if (wv != null) wv.setKeepScreenOn(on); } catch (Exception e) {} } }); }

        @JavascriptInterface
        public void setOverlayConfig(String json) {
            try { getSharedPreferences("huxuh_prefs", MODE_PRIVATE).edit().putString("overlay_cfg", json == null ? "{}" : json).apply(); } catch (Exception e) {}
            HuXuhAccessibilityService svc = HuXuhAccessibilityService.get();
            if (svc != null) svc.setOverlayConfig(json);
        }

        @JavascriptInterface
        public void continuePlayback() { MainActivity.this.runOnUiThread(new Runnable() { @Override public void run() { runWhenServiceReady(new Runnable() { @Override public void run() { HuXuhAccessibilityService svc = HuXuhAccessibilityService.get(); if (svc != null) svc.continuePlayback(); } }); } }); }

        @JavascriptInterface
        public void testTap(float x, float y) { HuXuhAccessibilityService svc = HuXuhAccessibilityService.get(); if (svc != null) svc.testTap(x, y); }

        @JavascriptInterface
        public String getAccessibilityState() {
            JSONObject o = new JSONObject();
            try {
                o.put("enabled", HuXuhAccessibilityService.isServiceEnabled(MainActivity.this));
                o.put("connected", HuXuhAccessibilityService.isReady());
            } catch (Exception e) {}
            return o.toString();
        }

        @JavascriptInterface
        public void openBatterySettings() { MainActivity.this.runOnUiThread(new Runnable() { @Override public void run() {
            try {
                Intent i = new Intent(android.provider.Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS);
                i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                startActivity(i);
            } catch (Exception e) {
                try { startActivity(new Intent(android.provider.Settings.ACTION_SETTINGS)); } catch (Exception ex) {}
            }
        } }); }

        @JavascriptInterface
        public void openAutostartSettings() { MainActivity.this.runOnUiThread(new Runnable() { @Override public void run() {
            String[][] tries = {
                { "com.miui.securitycenter", "com.miui.permcenter.autostart.AutoStartManagementActivity" },
                { "com.huawei.systemmanager", "com.huawei.systemmanager.startupmgr.ui.StartupNormalAppListActivity" },
                { "com.coloros.safecenter", "com.coloros.safecenter.permission.startup.StartupAppListActivity" },
                { "com.vivo.permissionmanager", "com.vivo.permissionmanager.activity.BgStartUpManagerActivity" }
            };
            for (String[] t : tries) {
                try {
                    Intent i = new Intent();
                    i.setClassName(t[0], t[1]);
                    i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                    startActivity(i);
                    return;
                } catch (Exception ignored) {}
            }
            try {
                Intent i = new Intent(android.provider.Settings.ACTION_APPLICATION_DETAILS_SETTINGS, android.net.Uri.parse("package:" + getPackageName()));
                i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                startActivity(i);
            } catch (Exception ignored) {}
        } }); }
    }
}
