package de.matthiasmachnik.pultapp;

import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;

/**
 * Was am Mischpult liegt: Kanäle, Gruppen und Cues.
 *
 * <p>Muss mit {@code pultapp/show.py} übereinstimmen. Ein Test vergleicht beide.
 */
final class Show {
    private Show() {}

    record Channel(String name, int number) {
        String address() {
            return String.format(Locale.ROOT, "/ch/%02d/mix/on", number);
        }
    }

    record Group(String name, int dca, List<Channel> channels) {
        String address() {
            return "/dca/" + dca + "/on";
        }

        String fader() {
            return "/dca/" + dca + "/fader";
        }
    }

    static final Channel PULPIT = new Channel("Pult", 1);
    static final Group PREACHER = new Group("Prediger", 1,
            List.of(PULPIT, new Channel("Prediger", 2), new Channel("Übersetzer", 3)));
    static final Group VOCALS = new Group("Vocals", 2,
            List.of(new Channel("Gesangleiter", 4), new Channel("Grün", 5), new Channel("Rot", 6)));
    static final Group STREAM = new Group("Stream", 8, List.of());

    /** Name und Position in der Show. Die Zählung beginnt bei 0. */
    static final Map<Integer, String> CUES = new LinkedHashMap<>();

    static {
        String[] names = {
            "Stille Zeit", "Musiker", "Einleitung", "Gebet", "Special", "Predigt", "Ausleitung",
            "Musiker", "Stille Zeit"
        };
        for (int i = 0; i < names.length; i++) CUES.put(i, names[i]);
    }

    /** Markierte Zeile der Seite "Scenes" am Pult und welche Liste dort offen ist. */
    static final String POSITION = "/-show/prepos/current";
    static final String CONTROL = "/-prefs/show_control";
    static final int CONTROL_CUES = 0;

    /** Alles, was die App regelmäßig abfragt. */
    static List<String> addresses() {
        List<String> result = new ArrayList<>();
        for (Group group : List.of(PREACHER, VOCALS)) {
            result.add(group.address());
            result.add(group.fader());
            for (Channel channel : group.channels()) result.add(channel.address());
        }
        result.addAll(List.of(STREAM.address(), POSITION, CONTROL));
        return result;
    }
}
