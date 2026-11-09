package com.furqon.app;

import android.app.Application;

public class App extends Application {
    @Override
    public void onCreate() {
        super.onCreate();
        NotificationHelper.createChannels(this);
        if (Prefs.of(this).paired()) SyncJobService.schedule(this);
        if (Prefs.of(this).controlEnabled()) NotificationHelper.showControlActive(this);
    }
}
