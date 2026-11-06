package com.furqon.app;

/** Telefonda o'rnatiladigan bitta budilnik yoki eslatma. Android'ga bog'liq emas (JDK'da sinaladi). */
final class ScheduleItem {
    static final String ALARM = "alarm";
    static final String REMINDER = "reminder";

    String key = "";
    String kind = REMINDER;
    long serverId = 0;
    String title = "";
    String body = "";
    String priority = "normal";
    String repeat = "";
    int hour = 0;
    int minute = 0;
    int snoozeMin = 5;
    long triggerMs = 0;

    int requestCode() {
        return key.hashCode() & 0x7fffffff;
    }

    boolean isAlarm() {
        return ALARM.equals(kind);
    }

    /** Takrorlanmaslik kaliti: server push va mahalliy signal bir xil eslatmani bir marta ko'rsatishi uchun. */
    static String reminderKey(String title, long triggerMs) {
        return title + "|" + (triggerMs / 60000L);
    }

    ScheduleItem copy() {
        ScheduleItem c = new ScheduleItem();
        c.key = key; c.kind = kind; c.serverId = serverId; c.title = title; c.body = body;
        c.priority = priority; c.repeat = repeat; c.hour = hour; c.minute = minute;
        c.snoozeMin = snoozeMin; c.triggerMs = triggerMs;
        return c;
    }
}
