package de.matthiasmachnik.pultapp;

import static java.util.Map.entry;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.stream.Collectors;

/**
 * Was am Mischpult liegt: Kanäle, Gruppen, Monitore und Cues.
 *
 * <p>Muss mit {@code pultapp/show.py} übereinstimmen. Ein Test vergleicht beide. Die Mikros und
 * die Busse der Monitore sind nur die Vorgabe, man kann sie in der App ändern.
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

    /** Weg eines Kanals in einen Bus. Sein Pegel gilt nur für diesen Bus. */
    record Send(int channel, int bus) {
        String fader() {
            return String.format(Locale.ROOT, "/ch/%02d/mix/%02d/level", channel, bus);
        }

        String address() {
            return String.format(Locale.ROOT, "/ch/%02d/mix/%02d/on", channel, bus);
        }

        /** Wo der Kanal abgegriffen wird. Das Pult speichert es je Buspaar beim ungeraden Bus. */
        String tap() {
            return String.format(Locale.ROOT, "/ch/%02d/mix/%02d/type", channel, (bus - 1) | 1);
        }
    }

    /** Ein Bühnenmonitor. {@code name} ist der Titel seines Tabs. */
    record Monitor(String name, int bus) {
        /** 0, wenn der Bus am Pult in keiner DCA-Gruppe ist. */
        int dca() {
            return BUS_DCAS.getOrDefault(bus, 0);
        }

        String address() {
            return String.format(Locale.ROOT, "/bus/%02d/mix/on", bus);
        }

        String fader() {
            return String.format(Locale.ROOT, "/bus/%02d/mix/fader", bus);
        }

        String dcaAddress() {
            return dca() == 0 ? null : "/dca/" + dca() + "/on";
        }

        /** Alles, was für diesen Monitor abgefragt wird. 0 steht für einen leeren Platz. */
        List<String> addresses(int[] chosen) {
            List<String> result = new ArrayList<>(List.of(address(), fader()));
            if (dca() != 0) result.add(dcaAddress());
            for (int channel : chosen) {
                if (channel == 0) continue;
                Send send = new Send(channel, bus);
                result.addAll(List.of(send.fader(), send.address(), send.tap()));
            }
            return result;
        }

        /** Liest die gespeicherte Auswahl. Fehlt sie oder ist sie ungültig, gilt die übliche. */
        int[] parse(String saved) {
            int[] result = parseSlots(saved, MONITOR_SLOTS);
            if (result == null) {
                result = slots(MONITOR_CHANNELS.getOrDefault(bus, List.of()), MONITOR_SLOTS);
            }
            compact(result);
            return result;
        }
    }

    /** Was auf den Tabs "Mikros" und der Monitore liegt. */
    record Layout(Group preacher, Group vocals, List<Monitor> monitors) {
        List<Group> groups() {
            return List.of(preacher, vocals);
        }

        /**
         * Alles, was „Pult-Mikro“ stumm schaltet, bevor es die Gruppe öffnet.
         *
         * <p>Die üblichen Kanäle gehören am Pult auch dann zur Gruppe, wenn man sie im Tab
         * ausblendet. Sonst wären sie danach unbemerkt offen.
         */
        Group pulpitGroup() {
            Set<Channel> channels = new LinkedHashSet<>(PREACHER.channels());
            channels.addAll(preacher.channels());
            return new Group(PREACHER.name(), PREACHER.dca(), List.copyOf(channels));
        }

        /** Alles, was die App immer abfragt. Dazu kommt der gerade sichtbare Monitor. */
        List<String> addresses() {
            Set<String> result = new LinkedHashSet<>();
            for (Group group : List.of(preacher, vocals, pulpitGroup())) {
                result.add(group.address());
                result.add(group.fader());
                for (Channel channel : group.channels()) result.add(channel.address());
            }
            result.addAll(List.of(STREAM.address(), POSITION, CONTROL));
            return List.copyOf(result);
        }
    }

    /** Liest Kanäle wie "1-2-0". 0 ist ein leerer Platz. Liefert null, wenn etwas nicht stimmt. */
    static int[] parseSlots(String saved, int count) {
        String[] parts = saved.split("-");
        if (parts.length != count) return null;
        int[] result = new int[count];
        Set<Integer> used = new HashSet<>();
        for (int i = 0; i < count; i++) {
            if (!parts[i].matches("\\d{1,2}")) return null;
            result[i] = Integer.parseInt(parts[i]);
            if (result[i] > CHANNEL_COUNT || result[i] != 0 && !used.add(result[i])) return null;
        }
        return result;
    }

    static int[] slots(List<Integer> channels, int count) {
        int[] result = new int[count];
        for (int i = 0; i < channels.size(); i++) result[i] = channels.get(i);
        return result;
    }

    /** Rückt gewählte Kanäle ohne Lücken nach vorn. */
    static void compact(int[] slots) {
        int[] chosen = Arrays.stream(slots).filter(channel -> channel != 0).toArray();
        Arrays.fill(slots, 0);
        System.arraycopy(chosen, 0, slots, 0, chosen.length);
    }

    static String join(int[] slots) {
        return Arrays.stream(slots).mapToObj(String::valueOf).collect(Collectors.joining("-"));
    }

    static Group group(Group kind, int[] slots) {
        return new Group(kind.name(), kind.dca(), Arrays.stream(slots).filter(n -> n != 0)
                .mapToObj(n -> new Channel(channelName(n), n)).toList());
    }

    static final Channel PULPIT = new Channel("Pult", 1);
    static final Group PREACHER = new Group("Prediger", 1,
            List.of(PULPIT, new Channel("Prediger", 2), new Channel("Übersetzer", 3)));
    static final Group VOCALS = new Group("Vocals", 2,
            List.of(new Channel("Gesangleiter", 4), new Channel("Grün", 5), new Channel("Rot", 6)));
    static final Group STREAM = new Group("Stream", 8, List.of());

    static final int MIC_SLOTS = 6;

    static final int BUS_COUNT = 16;
    static final List<Monitor> MONITORS = List.of(new Monitor("Monitor Keyb", 11),
            new Monitor("Monitor Pult", 12), new Monitor("Monitor Key2", 13));
    static final int MONITOR_SLOTS = 16;

    /** Kanäle eines Monitors, solange man nichts anderes wählt. Bei anderen Bussen ist er leer. */
    static final Map<Integer, List<Integer>> MONITOR_CHANNELS = Map.of(
            11, List.of(1, 2, 3, 4),
            12, List.of(1, 2, 3, 4, 5, 6, 15, 16),
            13, List.of(1, 2, 3, 4, 15, 16));

    /** Busse, die am Pult in einer DCA-Gruppe sind. */
    static final Map<Integer, Integer> BUS_DCAS = Map.of(9, 5, 10, 5, 12, 7, 15, 6, 16, 6);

    /** Vorgabe bei Auslieferung. */
    static final Layout DEFAULT = new Layout(PREACHER, VOCALS, MONITORS);

    /** Bei diesem Abgriff ist der Kanal dem Bus fest zugeordnet, ohne eigenen Pegel. */
    static final int TAP_SUBGROUP = 5;

    static final int CHANNEL_COUNT = 32;
    private static final Map<Integer, String> CHANNEL_NAMES = Map.ofEntries(
            entry(1, "Pult"), entry(2, "Prediger"), entry(3, "Übersetzer"),
            entry(4, "Gesangleiter"), entry(5, "Grün"), entry(6, "Rot"),
            entry(7, "Raum L"), entry(8, "Raum R"), entry(9, "Piano L"), entry(10, "Piano R"),
            entry(11, "Bass"), entry(12, "Mandoline"), entry(13, "Klarinette"),
            entry(14, "AcousticGtr"), entry(15, "Keys L"), entry(16, "Keys R"),
            entry(17, "PC L"), entry(18, "PC R"), entry(19, "CD L"), entry(20, "CD R"),
            entry(24, "Transl.AUX1"), entry(25, "Gast"), entry(32, "RTA Mic"));

    static String channelName(int number) {
        return CHANNEL_NAMES.getOrDefault(number, "Kanal " + number);
    }

    static String busName(int number) {
        return MONITORS.stream().filter(monitor -> monitor.bus() == number)
                .map(Monitor::name).findFirst().orElse("Bus " + number);
    }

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
}
