package com.furqon.app;

import android.accessibilityservice.AccessibilityService;
import android.view.accessibility.AccessibilityEvent;

/**
 * Boshqa ilovalarni boshqarish uchun xizmat (8-bosqichda kengayadi). Hozircha hech narsani o'qimaydi va bosmaydi:
 * u faqat foydalanuvchi sozlamalarda yoqqanini bilish uchun.
 */
public class FurqonAccessibilityService extends AccessibilityService {
    static volatile boolean connected = false;

    @Override
    protected void onServiceConnected() {
        connected = true;
        AppLog.add(this, "Maxsus imkoniyatlar xizmati yoqildi");
    }

    @Override
    public void onAccessibilityEvent(AccessibilityEvent event) { }

    @Override
    public void onInterrupt() { }

    @Override
    public boolean onUnbind(android.content.Intent intent) {
        connected = false;
        return super.onUnbind(intent);
    }
}
