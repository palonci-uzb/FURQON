package com.furqon.app;

import android.accessibilityservice.AccessibilityService;
import android.graphics.Bitmap;
import android.hardware.HardwareBuffer;
import android.os.Build;
import android.view.Display;
import android.accessibilityservice.GestureDescription;
import android.graphics.Path;
import android.graphics.Rect;
import android.os.Bundle;
import android.view.accessibility.AccessibilityEvent;
import android.view.accessibility.AccessibilityNodeInfo;

import java.util.ArrayList;
import java.util.List;

import java.io.ByteArrayOutputStream;

/**
 * Maxsus imkoniyatlar xizmati: ekran rasmi, «Bosh ekran», «Orqaga» — va FAQAT «Ishonch oynasi» ochiq paytda
 * ekranni o'qish/bosish/yozish/aylantirish (CommandRunner buni tekshiradi). Hodisalarni tinglamaydi, klaviaturani kuzatmaydi,
 * parol maydonlarini hech qachon o'qimaydi.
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

    /** Boshqa ilovani ochish: xizmat kontekstidan boshlash Android 10+ ning "fonda ochish" cheklovidan o'tadi. */
    static boolean startFromService(android.content.Intent i) {
        FurqonAccessibilityService s = instance;
        if (s == null) return false;
        try {
            i.addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK);
            s.startActivity(i);
            return true;
        } catch (RuntimeException e) {
            return false;
        }
    }

    // ---------- ekranni o'qish / bosish (FAQAT ishonch oynasida chaqiriladi) ----------
    private static final List<AccessibilityNodeInfo> LAST = new ArrayList<>();
    private static final List<String> LAST_TXT = new ArrayList<>();

    private static String label(AccessibilityNodeInfo n) {
        CharSequence t = n.getText();
        if (t == null || t.length() == 0) t = n.getContentDescription();
        if (t == null || t.length() == 0) t = n.getHintText();
        return t == null ? "" : t.toString().replaceAll("\\s+", " ").trim();
    }

    private static void walk(AccessibilityNodeInfo n, int depth, List<AccessibilityNodeInfo> out) {
        if (n == null || depth > 40 || out.size() >= 120 || !n.isVisibleToUser()) return;
        String l = n.isPassword() ? "" : label(n);
        boolean useful = n.isClickable() || n.isEditable() || n.isScrollable() || n.isCheckable() || !l.isEmpty();
        if (useful) out.add(n);
        for (int i = 0; i < n.getChildCount(); i++) walk(n.getChild(i), depth + 1, out);
    }

    /** Ekrandagi ko'rinadigan elementlar ro'yxati: «[0] tugma: Qidirish». Parol maydoni matni yashiriladi. */
    static synchronized String snapshot() {
        FurqonAccessibilityService s = instance;
        if (s == null) return null;
        AccessibilityNodeInfo root = s.getRootInActiveWindow();
        if (root == null) return "";
        LAST.clear();
        LAST_TXT.clear();
        walk(root, 0, LAST);
        StringBuilder sb = new StringBuilder();
        sb.append("Ilova: ").append(root.getPackageName()).append('\n');
        for (int i = 0; i < LAST.size(); i++) {
            AccessibilityNodeInfo n = LAST.get(i);
            String l = n.isPassword() ? "[parol maydoni]" : label(n);
            if (l.length() > 80) l = l.substring(0, 80);
            LAST_TXT.add(l.toLowerCase());
            String kind = n.isEditable() ? "yozish" : n.isClickable() ? "tugma" : n.isScrollable() ? "ro'yxat" : "matn";
            Rect rb = new Rect();
            n.getBoundsInScreen(rb);
            sb.append('[').append(i).append("] ").append(kind).append(": ").append(l)
              .append(" @").append(rb.centerX()).append(',').append(rb.centerY()).append('\n');
            if (sb.length() > 5500) break;
        }
        return sb.toString();
    }

    private static AccessibilityNodeInfo clickable(AccessibilityNodeInfo n) {
        for (int i = 0; n != null && i < 6; i++) {
            if (n.isClickable()) return n;
            n = n.getParent();
        }
        return null;
    }

    private static boolean tap(AccessibilityNodeInfo n) {
        Rect r = new Rect();
        n.getBoundsInScreen(r);
        FurqonAccessibilityService s = instance;
        if (s == null || r.isEmpty()) return false;
        Path p = new Path();
        p.moveTo(r.exactCenterX(), r.exactCenterY());
        GestureDescription.Builder b = new GestureDescription.Builder();
        b.addStroke(new GestureDescription.StrokeDescription(p, 0, 60));
        return s.dispatchGesture(b.build(), null, null);
    }

    static synchronized String click(int index, String text) {
        if (instance == null) return "Maxsus imkoniyatlar yoqilmagan";
        if (LAST.isEmpty()) snapshot();
        if (index < 0 && text != null && !text.isEmpty()) {
            String q = text.toLowerCase();
            for (int i = 0; i < LAST_TXT.size(); i++) {
                if (LAST_TXT.get(i).contains(q)) { index = i; break; }
            }
        }
        if (index < 0 || index >= LAST.size()) return "Element topilmadi (avval ui_snapshot qiling)";
        AccessibilityNodeInfo n = LAST.get(index);
        if (n.isPassword()) return "Parol maydoniga tegilmaydi";
        n.refresh();
        AccessibilityNodeInfo c = clickable(n);
        boolean ok = c != null && c.performAction(AccessibilityNodeInfo.ACTION_CLICK);
        if (!ok) ok = tap(n);
        return ok ? "" : "Bosilmadi";
    }

    static synchronized String type(String text, boolean submit) {
        FurqonAccessibilityService s = instance;
        if (s == null) return "Maxsus imkoniyatlar yoqilmagan";
        AccessibilityNodeInfo root = s.getRootInActiveWindow();
        AccessibilityNodeInfo f = root == null ? null : root.findFocus(AccessibilityNodeInfo.FOCUS_INPUT);
        if (f == null && root != null) {
            List<AccessibilityNodeInfo> all = new ArrayList<>();
            walk(root, 0, all);
            for (AccessibilityNodeInfo n : all) if (n.isEditable() && !n.isPassword()) { f = n; break; }
        }
        if (f == null) return "Yozish maydoni topilmadi";
        if (f.isPassword()) return "Parol maydoniga yozilmaydi";
        Bundle b = new Bundle();
        b.putCharSequence(AccessibilityNodeInfo.ACTION_ARGUMENT_SET_TEXT_CHARSEQUENCE, text);
        if (!f.performAction(AccessibilityNodeInfo.ACTION_SET_TEXT, b)) return "Yozilmadi";
        if (submit && Build.VERSION.SDK_INT >= 30) f.performAction(AccessibilityNodeInfo.AccessibilityAction.ACTION_IME_ENTER.getId());
        return "";
    }

    static boolean tapAt(int x, int y) {
        FurqonAccessibilityService s = instance;
        if (s == null) return false;
        Path p = new Path();
        p.moveTo(x, y);
        GestureDescription.Builder b = new GestureDescription.Builder();
        b.addStroke(new GestureDescription.StrokeDescription(p, 0, 60));
        return s.dispatchGesture(b.build(), null, null);
    }

    static boolean swipe(int x1, int y1, int x2, int y2) {
        FurqonAccessibilityService s = instance;
        if (s == null) return false;
        Path p = new Path();
        p.moveTo(x1, y1);
        p.lineTo(x2, y2);
        GestureDescription.Builder b = new GestureDescription.Builder();
        b.addStroke(new GestureDescription.StrokeDescription(p, 0, 350));
        return s.dispatchGesture(b.build(), null, null);
    }

    static synchronized String scroll(boolean down) {
        FurqonAccessibilityService s = instance;
        if (s == null) return "Maxsus imkoniyatlar yoqilmagan";
        AccessibilityNodeInfo root = s.getRootInActiveWindow();
        if (root == null) return "Ekran o'qilmadi";
        List<AccessibilityNodeInfo> all = new ArrayList<>();
        walk(root, 0, all);
        for (AccessibilityNodeInfo n : all) {
            if (n.isScrollable() && n.performAction(down ? AccessibilityNodeInfo.ACTION_SCROLL_FORWARD
                                                          : AccessibilityNodeInfo.ACTION_SCROLL_BACKWARD)) return "";
        }
        return "Aylantiriladigan joy topilmadi";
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
