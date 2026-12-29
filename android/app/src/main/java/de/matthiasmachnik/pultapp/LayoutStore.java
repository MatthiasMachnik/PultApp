package de.matthiasmachnik.pultapp;

import android.content.SharedPreferences;
import java.util.ArrayList;
import java.util.Collections;
import java.util.HashSet;
import java.util.List;
import java.util.Set;

/** Belegung der Tabs, wie sie auf diesem Gerät gespeichert ist. */
final class LayoutStore {
    private LayoutStore() {}

    /** Fehlt etwas oder ist es ungültig, gilt die Vorgabe. */
    static Show.Layout load(SharedPreferences settings) {
        Show.Group preacher = group(settings, Show.PREACHER);
        Show.Group vocals = group(settings, Show.VOCALS);
        Set<Integer> used = new HashSet<>();
        for (Show.Group group : List.of(preacher, vocals)) {
            for (Show.Channel channel : group.channels()) {
                if (used.add(channel.number())) continue;
                return new Show.Layout(Show.PREACHER, Show.VOCALS, monitors(settings));
            }
        }
        return new Show.Layout(preacher, vocals, monitors(settings));
    }

    static void save(SharedPreferences settings, Show.Layout layout) {
        SharedPreferences.Editor editor = settings.edit();
        for (Show.Group group : layout.groups()) {
            editor.putString("mics dca " + group.dca(), Show.join(slots(group)));
        }
        editor.putInt("monitor order", 2);
        for (int i = 0; i < layout.monitors().size(); i++) {
            editor.putInt("monitor tab " + (i + 1) + " bus", layout.monitors().get(i).bus());
            editor.putString("monitor tab " + (i + 1) + " name", layout.monitors().get(i).name());
        }
        editor.apply();
    }

    static int[] slots(Show.Group group) {
        return Show.slots(
                group.channels().stream().map(Show.Channel::number).toList(), Show.MIC_SLOTS);
    }

    private static Show.Group group(SharedPreferences settings, Show.Group usual) {
        int[] slots = Show.parseSlots(
                settings.getString("mics dca " + usual.dca(), ""), Show.MIC_SLOTS);
        return slots == null ? usual : Show.group(usual, slots);
    }

    private static List<Show.Monitor> monitors(SharedPreferences settings) {
        List<Show.Monitor> result = new ArrayList<>();
        Set<Integer> used = new HashSet<>();
        for (int i = 0; i < Show.MONITORS.size(); i++) {
            Show.Monitor usual = Show.MONITORS.get(i);
            int bus = settings.getInt("monitor tab " + (i + 1) + " bus", usual.bus());
            String name = settings.getString("monitor tab " + (i + 1) + " name", usual.name());
            if (bus < 1 || bus > Show.BUS_COUNT || !used.add(bus)) return Show.MONITORS;
            result.add(new Show.Monitor(name.isBlank() ? "Bus " + bus : name.strip(), bus));
        }
        // Bis 2.10 stand "Monitor Pult" (Bus 12) an zweiter Stelle, seitdem vorn.
        if (!settings.contains("monitor order") && result.get(1).bus() == 12) {
            Collections.swap(result, 0, 1);
        }
        return result;
    }
}
