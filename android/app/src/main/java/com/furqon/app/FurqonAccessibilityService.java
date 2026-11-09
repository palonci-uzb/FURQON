package com.furqon.app;

import android.accessibilityservice.AccessibilityService;
import android.graphics.Bitmap;
import android.hardware.HardwareBuffer;
import android.os.Build;
import android.view.Display;
import android.view.accessibility.AccessibilityEvent;

import java.io.ByteArrayOutputStream;

/**
 * Maxsus imkoniyatlar xizmati. FAQAT uchta ish qiladi: ekran rasmi (Android 11+), «Bosh ekran» va «Orqaga».
 * Ekrandagi matnni o'qimaydi (canRetrieveWindowContent=false), hodisalarni tinglamaydi, klaviaturani kuzatmaydi.
 * Hech qaysi amal foydalanuvchining Telegramdagi buyrug'isiz bajarilmaydi.
 */
public class FurqonAccessibilityService extends AccessibilityService {
    static volatile boolean connected = false;
    static volatile FurqonAccessibilityService instance = null;

    interface ShotCallback {
        void done(byte[] jpeg, String error);
    }

    @Override
    protected void onServiceConnected() {
        connected = true;
        instance = this;
        AppLog.add(this, "Maxsus imkoniyatlar xizmati yoqildi");
    }

    @Override
    public void onAccessibilityEvent(AccessibilityEvent event) { }

    @Override
    public void onInterrupt() { }

    @Override
    public boolean onUnbind(android.content.Intent intent) {
        connected = false;
        instance = null;
        return super.onUnbind(intent);
    }

    static boolean canScreenshot() {
        return connected && instance != null && Build.VERSION.SDK_INT >= 30;
    }

    /** GLOBAL_ACTION_HOME / GLOBAL_ACTION_BACK. */
    static boolean global(int action) {
        FurqonAccessibilityService s = instance;
        return s != null && s.performGlobalAction(action);
    }

    /** Ekran rasmini JPEG qilib beradi (eng uzun tomoni 1280 px, sifat 70). FLAG_SECURE oynalar (bank) qora chiqadi. */
    static void screenshot(ShotCallback cb) {
        final FurqonAccessibilityService s = instance;
        if (s == null) {
            cb.done(null, "Maxsus imkoniyatlar yoqilmagan");
            return;
        }
        if (Build.VERSION.SDK_INT < 30) {
            cb.done(null, "Android 11 dan past: ekran rasmi qo'llanmaydi");
            return;
        }
        try {
            s.takeScreenshot(Display.DEFAULT_DISPLAY, s.getMainExecutor(), new TakeScreenshotCallback() {
                @Override
                public void onSuccess(ScreenshotResult result) {
                    try (HardwareBuffer hb = result.getHardwareBuffer()) {
                        Bitmap hw = Bitmap.wrapHardwareBuffer(hb, result.getColorSpace());
                        if (hw == null) {
                            cb.done(null, "Rasm olinmadi");
                            return;
                        }
                        Bitmap soft = hw.copy(Bitmap.Config.ARGB_8888, false);
                        hw.recycle();
                        int[] sz = ControlLogic.shotSize(soft.getWidth(), soft.getHeight(), 1280);
                        Bitmap out = (sz[0] == soft.getWidth()) ? soft : Bitmap.createScaledBitmap(soft, sz[0], sz[1], true);
                        ByteArrayOutputStream bo = new ByteArrayOutputStream();
                        out.compress(Bitmap.CompressFormat.JPEG, 70, bo);
                        cb.done(bo.toByteArray(), "");
                    } catch (Exception e) {
                        cb.done(null, "Rasm tayyorlanmadi: " + e.getClass().getSimpleName());
                    }
                }

                @Override
                public void onFailure(int errorCode) {
                    cb.done(null, "Ekran rasmi xatosi (kod " + errorCode + ")");
                }
            });
        } catch (Exception e) {
            cb.done(null, "Ekran rasmi xatosi: " + e.getClass().getSimpleName());
        }
    }
}
