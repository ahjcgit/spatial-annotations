package org.spatial.annotations.scene01report;

import android.app.Activity;
import android.os.Bundle;
import android.view.KeyEvent;
import android.view.View;
import android.view.WindowManager;
import android.webkit.JavascriptInterface;
import android.webkit.WebView;
import android.widget.LinearLayout;

public class Report extends Activity {
    final WebView[] eyes = new WebView[2];
    int page = 0;
    public class Controls {
        @JavascriptInterface public void step(int delta) {
            runOnUiThread(() -> turn(Integer.signum(delta)));
        }
    }
    void turn(int delta) {
        page = (page + delta + 10) % 10;
        for (WebView eye : eyes) eye.evaluateJavascript("show(" + page + ")", null);
    }
    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        getWindow().getDecorView().setSystemUiVisibility(5894);
        LinearLayout row = new LinearLayout(this);
        setContentView(row);
        for (int i = 0; i < 2; i++) {
            final int other = 1-i;
            WebView eye = new WebView(this);
            eyes[i] = eye;
            eye.getSettings().setJavaScriptEnabled(true);
            eye.getSettings().setBlockNetworkLoads(true);
            eye.getSettings().setAllowContentAccess(false);
            eye.getSettings().setTextZoom(100);
            eye.setBackgroundColor(0xff101820);
            eye.setOnScrollChangeListener((View v,int x,int y,int oldX,int oldY) -> {
                if (eyes[other] != null && eyes[other].getScrollY() != y) eyes[other].scrollTo(0,y);
            });
            eye.addJavascriptInterface(new Controls(),"Glasses");
            row.addView(eye,new LinearLayout.LayoutParams(0,-1,1));
            eye.loadUrl("file:///android_asset/report.html");
        }
    }
    @Override public boolean onKeyDown(int key, KeyEvent event) {
        if(key == KeyEvent.KEYCODE_DPAD_RIGHT || key == KeyEvent.KEYCODE_BUTTON_A || key == KeyEvent.KEYCODE_DPAD_CENTER) {turn(1);return true;}
        if(key == KeyEvent.KEYCODE_DPAD_LEFT) {turn(-1);return true;}
        return super.onKeyDown(key,event);
    }
}
