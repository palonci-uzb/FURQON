package com.furqon.app;

import java.nio.file.Files;
import java.nio.file.Paths;
import java.util.List;

/** Python (furqon/control/actions.py) bilan solishtirish: bir xil kirishga bir xil qaror (yaroqli/rad). */
public class ControlLogicTest {
    static int fails = 0;

    static void check(String name, boolean cond) {
        if (!cond) { fails++; System.out.println("  XATO   " + name); }
    }

    public static void main(String[] args) throws Exception {
        List<String> lines = Files.readAllLines(Paths.get(args[0]));
        int n = 0, bad = 0;
        for (String line : lines) {
            if (line.isEmpty()) continue;
            String[] p = line.split("\t", -1);
            String action = p[0], a = p[1], b = p[2], c = p[3];
            boolean expect = p[4].equals("1");
            String err;
            switch (action) {
                case "open_app": err = ControlLogic.checkApp(a); break;
                case "open_url": err = ControlLogic.checkUrl(a); break;
                case "open_maps": err = ControlLogic.checkMaps(a, b, c); break;
                case "show_message": err = ControlLogic.checkText(a); break;
                default: err = ControlLogic.knownAction(action) ? null : "noma'lum";
            }
            boolean ok = err == null;
            n++;
            if (ok != expect) { bad++; System.out.println("  FARQ   " + action + " [" + a + "|" + b + "|" + c + "] python=" + expect + " java=" + ok); }
        }
        check("parity", bad == 0);
        check("no tool actions", !ControlLogic.knownAction("tap") && !ControlLogic.knownAction("shell") && !ControlLogic.knownAction(null)
            && !ControlLogic.knownAction("install") && ControlLogic.knownAction("screenshot"));
        check("maps uri query", ControlLogic.mapsUri("Chilonzor metro", "", "").equals("geo:0,0?q=Chilonzor%20metro"));
        check("maps uri unicode", ControlLogic.mapsUri("O'zbekiston", null, null).startsWith("geo:0,0?q=O%27zbekiston") || ControlLogic.mapsUri("O'zbekiston", null, null).startsWith("geo:0,0?q=O'zbekiston"));
        check("maps uri coord", ControlLogic.mapsUri("Ofis", "41.31", "69.28").equals("geo:41.31,69.28?q=41.31,69.28(Ofis)"));
        check("maps uri injection", !ControlLogic.mapsUri("a&b=c#d", "", "").contains("&") && !ControlLogic.mapsUri("a&b=c#d", "", "").contains("#"));
        check("expired", ControlLogic.expired(1000, 1001) && !ControlLogic.expired(1000, 1000) && !ControlLogic.expired(0, 5));
        int[] s = ControlLogic.shotSize(1080, 2400, 1280);
        check("shot downscale", s[1] == 1280 && s[0] == 576);
        s = ControlLogic.shotSize(800, 600, 1280);
        check("shot keep", s[0] == 800 && s[1] == 600);
        s = ControlLogic.shotSize(0, 0, 1280);
        check("shot zero", s[0] == 1 && s[1] == 1);
        System.out.println(fails == 0 ? "  OK     ControlLogic: " + n + " ta vektor Python bilan bir xil, qo'shimcha tekshiruvlar o'tdi" : "  XATO   ControlLogic: " + fails);
        System.exit(fails == 0 ? 0 : 1);
    }
}
