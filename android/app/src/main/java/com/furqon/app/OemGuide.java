package com.furqon.app;

import java.util.Locale;

/** Telefon ishlab chiqaruvchisiga qarab "fonda ishlash" yo'riqnomasi. Android'ga bog'liq emas. */
final class OemGuide {
    private OemGuide() {}

    static String family(String manufacturer) {
        String m = manufacturer == null ? "" : manufacturer.toLowerCase(Locale.ROOT).trim();
        if (m.contains("xiaomi") || m.contains("redmi") || m.contains("poco")) return "xiaomi";
        if (m.contains("samsung")) return "samsung";
        if (m.contains("huawei") || m.contains("honor")) return "huawei";
        if (m.contains("oppo") || m.contains("realme") || m.contains("oneplus")) return "oppo";
        if (m.contains("vivo") || m.contains("iqoo")) return "vivo";
        if (m.contains("tecno") || m.contains("infinix") || m.contains("itel")) return "transsion";
        return "generic";
    }

    static String title(String family) {
        switch (family) {
            case "xiaomi": return "Xiaomi / Redmi / POCO";
            case "samsung": return "Samsung";
            case "huawei": return "Huawei / Honor";
            case "oppo": return "Oppo / Realme / OnePlus";
            case "vivo": return "Vivo / iQOO";
            case "transsion": return "Tecno / Infinix / itel";
            default: return "Android";
        }
    }

    /** Menyu nomlari Android versiyasiga qarab biroz farq qiladi, shuning uchun yo'riqnoma taxminiy. */
    static String steps(String family) {
        switch (family) {
            case "xiaomi":
                return "1) Sozlamalar > Ilovalar > FURQON > Avto-ishga tushirish: YOQING.\n"
                     + "2) Shu sahifada Batareya tejash: \"Cheklovsiz\" ni tanlang.\n"
                     + "3) Oxirgi ilovalar oynasida FURQON kartasini pastga tortib qulflang.";
            case "samsung":
                return "1) Sozlamalar > Batareya > Fonda foydalanish chegaralari > \"Uxlamaydigan ilovalar\" ga FURQON'ni qo'shing.\n"
                     + "2) Sozlamalar > Ilovalar > FURQON > Batareya > \"Cheklovsiz\".";
            case "huawei":
                return "1) Sozlamalar > Batareya > Ilovalarni ishga tushirish > FURQON > \"Qo'lda boshqarish\".\n"
                     + "2) Avto-ishga tushirish, Boshqa ilovalar orqali ishga tushirish, Fonda ishlash: hammasini YOQING.";
            case "oppo":
                return "1) Sozlamalar > Batareya > FURQON > \"Fonda ishlashga ruxsat\" va \"Avto-ishga tushirish\".\n"
                     + "2) Ilova ma'lumotlari > Batareya > \"Cheklovsiz\".";
            case "vivo":
                return "1) Sozlamalar > Batareya > Fonda yuqori quvvat sarfi > FURQON'ga ruxsat bering.\n"
                     + "2) Ilovalar > FURQON > Avto-ishga tushirish: YOQING.";
            case "transsion":
                return "1) Telefon menejeri > Avto-ishga tushirish > FURQON: YOQING.\n"
                     + "2) Sozlamalar > Batareya > FURQON > \"Cheklovsiz\".";
            default:
                return "Sozlamalar > Ilovalar > FURQON > Batareya > \"Cheklovsiz\" (Optimallashtirmaslik) ni tanlang.";
        }
    }

    /** Ishlab chiqaruvchining avto-ishga tushirish sahifasi uchun (paket, sinf) nomzodlari. Topilmasa umumiy sahifa ochiladi. */
    static String[][] autostartCandidates(String family) {
        switch (family) {
            case "xiaomi":
                return new String[][]{{"com.miui.securitycenter", "com.miui.permcenter.autostart.AutoStartManagementActivity"}};
            case "huawei":
                return new String[][]{
                    {"com.huawei.systemmanager", "com.huawei.systemmanager.startupmgr.ui.StartupNormalAppListActivity"},
                    {"com.huawei.systemmanager", "com.huawei.systemmanager.optimize.process.ProtectActivity"}};
            case "oppo":
                return new String[][]{
                    {"com.coloros.safecenter", "com.coloros.safecenter.permission.startup.StartupAppListActivity"},
                    {"com.oppo.safe", "com.oppo.safe.permission.startup.StartupAppListActivity"}};
            case "vivo":
                return new String[][]{
                    {"com.vivo.permissionmanager", "com.vivo.permissionmanager.activity.BgStartUpManagerActivity"},
                    {"com.iqoo.secure", "com.iqoo.secure.ui.phoneoptimize.AddWhiteListActivity"}};
            default:
                return new String[0][0];
        }
    }
}
