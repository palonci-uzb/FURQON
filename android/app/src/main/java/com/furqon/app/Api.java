package com.furqon.app;

import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.SocketTimeoutException;
import java.net.URL;
import java.nio.charset.StandardCharsets;

/** FURQON serveri bilan aloqa (docs/ANDROID_API.md). Hamma metod bloklaydi: orqa oqimdan chaqiring. */
final class Api {
    private Api() {}

    static final class Result {
        int code = 0;                // 0 = tarmoq xatosi
        JSONObject json;
        String error = "";
        long ms = 0;

        boolean ok() { return code >= 200 && code < 300 && json != null && json.optBoolean("ok", false); }
        String serverError() { return json == null ? error : json.optString("error", error); }
    }

    /** "my-app.onrender.com" -> "https://my-app.onrender.com". HTTP qabul qilinmaydi. */
    static String normalizeUrl(String raw) {
        String s = raw == null ? "" : raw.trim();
        while (s.endsWith("/")) s = s.substring(0, s.length() - 1);
        if (s.isEmpty()) return "";
        if (s.startsWith("http://")) return "";
        if (!s.startsWith("https://")) s = "https://" + s;
        return s;
    }

    static Result request(String method, String url, String token, JSONObject body) {
        Result r = new Result();
        long t0 = System.currentTimeMillis();
        HttpURLConnection c = null;
        try {
            c = (HttpURLConnection) new URL(url).openConnection();
            c.setRequestMethod(method);
            c.setConnectTimeout(20000);
            c.setReadTimeout(30000);      // Render uyqudan uyg'onishi uzoq vaqt olishi mumkin
            c.setRequestProperty("Accept", "application/json");
            if (token != null && !token.isEmpty()) c.setRequestProperty("Authorization", "Bearer " + token);
            if (body != null) {
                byte[] data = body.toString().getBytes(StandardCharsets.UTF_8);
                c.setDoOutput(true);
                c.setRequestProperty("Content-Type", "application/json; charset=utf-8");
                c.setFixedLengthStreamingMode(data.length);
                try (OutputStream os = c.getOutputStream()) { os.write(data); }
            }
            r.code = c.getResponseCode();
            InputStream is = r.code >= 400 ? c.getErrorStream() : c.getInputStream();
            String text = is == null ? "" : readAll(is);
            try {
                r.json = new JSONObject(text);
            } catch (Exception e) {
                r.error = "javob JSON emas (HTTP " + r.code + ")";
            }
        } catch (SocketTimeoutException e) {
            r.error = "vaqt tugadi";
        } catch (Exception e) {
            r.error = "tarmoq: " + e.getClass().getSimpleName();
        } finally {
            if (c != null) c.disconnect();
            r.ms = System.currentTimeMillis() - t0;
        }
        return r;
    }

    private static String readAll(InputStream is) throws Exception {
        try (BufferedReader br = new BufferedReader(new InputStreamReader(is, StandardCharsets.UTF_8))) {
            ByteArrayOutputStream bo = new ByteArrayOutputStream();
            char[] buf = new char[4096];
            StringBuilder sb = new StringBuilder();
            int n;
            while ((n = br.read(buf)) > 0) sb.append(buf, 0, n);
            return sb.toString();
        }
    }

    // ---- aniq so'rovlar ----
    static Result register(String server, String code, String name, String fcm, JSONObject caps) {
        try {
            JSONObject b = new JSONObject().put("code", code).put("name", name).put("platform", "android")
                .put("caps", caps);
            if (fcm != null && !fcm.isEmpty()) b.put("fcm_token", fcm);
            return request("POST", server + "/api/v1/register", null, b);
        } catch (Exception e) {
            Result r = new Result();
            r.error = "so'rov tuzib bo'lmadi";
            return r;
        }
    }

    /** Xom baytlarni yuboradi (ekran rasmi). */
    static Result postBytes(Prefs p, String path, byte[] data, String contentType) {
        Result r = new Result();
        long t0 = System.currentTimeMillis();
        HttpURLConnection c = null;
        try {
            c = (HttpURLConnection) new URL(p.serverUrl() + path).openConnection();
            c.setRequestMethod("POST");
            c.setConnectTimeout(20000);
            c.setReadTimeout(45000);
            c.setRequestProperty("Accept", "application/json");
            c.setRequestProperty("Authorization", "Bearer " + p.token());
            c.setRequestProperty("Content-Type", contentType);
            c.setDoOutput(true);
            c.setFixedLengthStreamingMode(data.length);
            try (OutputStream os = c.getOutputStream()) { os.write(data); }
            r.code = c.getResponseCode();
            InputStream is = r.code >= 400 ? c.getErrorStream() : c.getInputStream();
            try {
                r.json = new JSONObject(is == null ? "" : readAll(is));
            } catch (Exception e) {
                r.error = "javob JSON emas (HTTP " + r.code + ")";
            }
        } catch (Exception e) {
            r.error = "tarmoq: " + e.getClass().getSimpleName();
        } finally {
            if (c != null) c.disconnect();
            r.ms = System.currentTimeMillis() - t0;
        }
        return r;
    }

    static Result get(Prefs p, String path) {
        return request("GET", p.serverUrl() + path, p.token(), null);
    }

    static Result post(Prefs p, String path, JSONObject body) {
        return request("POST", p.serverUrl() + path, p.token(), body == null ? new JSONObject() : body);
    }
}
