package com.furqon.app;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;

/** Telefon qayta yoqilganda, ilova yangilanganda yoki vaqt/mintaqa o'zgarganda jadvalni tiklaydi. */
public class BootReceiver extends BroadcastReceiver {
    @Override
    public void onReceive(Context ctx, Intent intent) {
        final Context c = ctx.getApplicationContext();
        final String act = intent.getAction() == null ? "" : intent.getAction();
        final PendingResult pr = goAsync();
        new Thread(() -> {
            try {
                AppLog.add(c, "Tizim signali: " + act.substring(act.lastIndexOf('.') + 1));
                NotificationHelper.createChannels(c);
                Scheduler.rescheduleFromStore(c);
                if (Prefs.of(c).paired()) {
                    SyncJobService.schedule(c);
                    Sync.run(c, "boot");
                }
            } finally {
                pr.finish();
            }
        }, "furqon-boot").start();
    }
}
