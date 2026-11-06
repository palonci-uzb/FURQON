package com.furqon.app;

import android.app.Activity;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.graphics.Color;
import android.graphics.Typeface;
import android.os.Build;
import android.os.Bundle;
import android.view.Gravity;
import android.view.View;
import android.view.WindowManager;
import android.widget.LinearLayout;
import android.widget.TextView;

import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.Locale;

/** Qulflangan ekran ustida chiqadigan budilnik oynasi. */
public class AlarmActivity extends Activity {
    private final BroadcastReceiver stopped = new BroadcastReceiver() {
        @Override
        public void onReceive(Context context, Intent intent) {
            finishAndRemoveTask();
        }
    };

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        if (Build.VERSION.SDK_INT >= 27) {
            setShowWhenLocked(true);
            setTurnScreenOn(true);
        }
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON
            | WindowManager.LayoutParams.FLAG_SHOW_WHEN_LOCKED
            | WindowManager.LayoutParams.FLAG_TURN_SCREEN_ON
            | WindowManager.LayoutParams.FLAG_DISMISS_KEYGUARD);

        String title = getIntent().getStringExtra("title");
        int snz = getIntent().getIntExtra("snz", 5);

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setGravity(Gravity.CENTER);
        root.setBackgroundColor(UiKit.BG);
        root.setPadding(UiKit.dp(this, 24), UiKit.dp(this, 24), UiKit.dp(this, 24), UiKit.dp(this, 24));

        TextView time = new TextView(this);
        time.setText(new SimpleDateFormat("HH:mm", Locale.US).format(new Date()));
        time.setTextSize(72);
        time.setTypeface(Typeface.DEFAULT_BOLD);
        time.setTextColor(UiKit.TEXT);
        time.setGravity(Gravity.CENTER);
        root.addView(time);

        TextView label = new TextView(this);
        label.setText(title == null || title.isEmpty() ? "Budilnik" : title);
        label.setTextSize(24);
        label.setTextColor(UiKit.ACCENT);
        label.setGravity(Gravity.CENTER);
        label.setPadding(0, UiKit.dp(this, 8), 0, UiKit.dp(this, 48));
        root.addView(label);

        View snooze = UiKit.button(this, snz + " daqiqadan keyin", UiKit.CARD2, UiKit.TEXT, v -> {
            startService(new Intent(this, AlarmService.class).setAction(AlarmService.ACTION_SNOOZE));
            finishAndRemoveTask();
        });
        View stop = UiKit.button(this, "O'chirish", Color.parseColor("#DC2626"), Color.WHITE, v -> {
            startService(new Intent(this, AlarmService.class).setAction(AlarmService.ACTION_DISMISS));
            finishAndRemoveTask();
        });
        ((TextView) stop).setTextSize(22);
        ((TextView) snooze).setTextSize(18);
        root.addView(snooze, UiKit.matchWrap(this, 0, 0, 0, 16));
        root.addView(stop, UiKit.matchWrap(this, 0, 0, 0, 0));
        setContentView(root);
    }

    @Override
    protected void onStart() {
        super.onStart();
        IntentFilter f = new IntentFilter(AlarmService.BROADCAST_STOPPED);
        if (Build.VERSION.SDK_INT >= 33) registerReceiver(stopped, f, Context.RECEIVER_NOT_EXPORTED);
        else registerReceiver(stopped, f);
    }

    @Override
    protected void onStop() {
        try {
            unregisterReceiver(stopped);
        } catch (IllegalArgumentException ignored) { }
        super.onStop();
    }

    @Override
    public void onBackPressed() {
        // budilnikni tasodifan yopib qo'ymaslik uchun orqaga tugmasi hech narsa qilmaydi
    }
}
