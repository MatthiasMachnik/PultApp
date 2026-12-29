package de.matthiasmachnik.pultapp;

import java.io.IOException;
import java.util.HashMap;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.function.LongSupplier;

/**
 * Zustand des Mischpults, wie ihn die App kennt. Verhält sich wie {@code pultapp/desk.py}.
 *
 * <p>Die App meldet sich bewusst nicht mit {@code /xremote} an, weil das Pult nur wenige solche
 * Anmeldungen zulässt.
 */
final class Desk {
    static final long REPLY_TIMEOUT_MS = 3500;
    static final long SETTLE_TIME_MS = 300;
    static final long UNMUTE_TIMEOUT_MS = 2000;

    interface Command {
        void send() throws IOException;
    }

    /** Eine Gruppe, die erst angeht, wenn die anderen Kanäle sicher stumm sind. */
    private record PendingUnmute(String group, String keep, List<String> others, long deadline) {}

    private final LongSupplier clock;
    private List<String> addresses = Show.DEFAULT.addresses();
    private final Map<String, Float> values = new HashMap<>();
    private final Set<String> confirmed = new HashSet<>();
    private final Map<String, Long> lastReply = new HashMap<>();
    private final Map<String, Long> ignoreUntil = new HashMap<>();
    private List<String> watched = List.of();
    private Mixer mixer;
    private String error = "";
    private PendingUnmute pending;

    Desk(Mixer mixer, LongSupplier clock) {
        this.mixer = mixer;
        this.clock = clock;
    }

    /** Wechselt das Pult und vergisst alles über das bisherige. */
    void setMixer(Mixer next) {
        mixer.close();
        mixer = next;
        values.clear();
        confirmed.clear();
        lastReply.clear();
        ignoreUntil.clear();
        pending = null;
        error = "";
    }

    /** Verwirft die Verbindung. Die nächste Abfrage baut sie neu auf. */
    void reconnect() {
        mixer.close();
    }

    /** Letzter bekannter Wert, oder null, solange das Pult nie geantwortet hat. */
    Float value(String address) {
        return values.get(address);
    }

    Boolean isOn(String address) {
        Float value = value(address);
        return value == null ? null : value == 1f;
    }

    boolean isReachable(String address) {
        Long last = lastReply.get(address);
        return last != null && clock.getAsLong() - last <= REPLY_TIMEOUT_MS;
    }

    /** Ob der Wert vom Pult stammt und nicht nur gesendet wurde. */
    boolean isConfirmed(String address) {
        return confirmed.contains(address) && isReachable(address);
    }

    boolean allReachable() {
        return addresses.stream().allMatch(this::isReachable) && watched.stream().allMatch(
                a -> a.endsWith("/type") ? values.containsKey(a) : isReachable(a));
    }

    /** Grund, warum der letzte Befehl nicht gesendet wurde, sonst leer. */
    String error() {
        return error;
    }

    /**
     * Fragt zusätzlich diese Werte ab, bis eine andere Auswahl kommt. So belasten nur die Regler
     * das Pult, die gerade zu sehen sind.
     */
    void watch(List<String> visible) {
        watched = visible;
        for (String address : visible) {
            if (address.endsWith("/type")) values.remove(address);
        }
        request(visible);
    }

    /** Legt neu fest, was immer abgefragt wird. */
    void setAddresses(List<String> always) {
        pending = null;
        addresses = always;
    }

    void requestAll() {
        request(addresses);
        request(watched);
    }

    private void request(List<String> wanted) {
        for (String address : wanted) {
            // Der Abgriff ändert sich im Betrieb nicht. Eine Antwort je Öffnen genügt.
            if (address.endsWith("/type") && values.containsKey(address)) continue;
            try {
                mixer.request(address);
            } catch (IOException ignored) {
                // Ist das Netzwerk weg, bleibt die Antwort aus und die Anzeige zeigt das.
            }
        }
    }

    void readReplies() {
        long now = clock.getAsLong();
        mixer.readReplies().forEach((address, value) -> {
            boolean known = addresses.contains(address) || watched.contains(address);
            if (!known || !isValid(address, value)) return;
            lastReply.put(address, now);
            // Kurz nach einem Befehl zeigen Antworten noch den alten Zustand.
            if (now >= ignoreUntil.getOrDefault(address, Long.MIN_VALUE)) {
                values.put(address, value);
                confirmed.add(address);
            }
        });
        continueUnmute(now);
    }

    private static boolean isValid(String address, float value) {
        if (address.endsWith("/on")) return value == 0 || value == 1;
        if (address.endsWith("/fader") || address.endsWith("/level")) return value >= 0 && value <= 1;
        return true;
    }

    /** Bricht ein begonnenes Anschalten ab, zum Beispiel wenn die App in den Hintergrund geht. */
    void cancelUnmute() {
        pending = null;
    }

    /**
     * Schaltet Kanal und Gruppe an, sodass nur dieser eine Kanal zu hören ist.
     *
     * <p>Zuerst werden alle anderen Kanäle stumm geschaltet. Befehle können unterwegs verloren
     * gehen. Die Gruppe geht deshalb erst an, wenn das Pult jeden Mute bestätigt hat.
     */
    void unmuteGroupFor(Show.Group group, Show.Channel channel) {
        pending = null;
        List<String> others = group.channels().stream()
                .filter(other -> !other.equals(channel)).map(Show.Channel::address).toList();
        for (String address : others) {
            if (!command(address, 0, () -> mixer.setOn(address, false))) return;
        }
        pending = new PendingUnmute(group.address(), channel.address(), others,
                clock.getAsLong() + UNMUTE_TIMEOUT_MS);
    }

    private void continueUnmute(long now) {
        if (pending == null) return;
        if (now > pending.deadline()) {
            pending = null;
            error = "Die Gruppe bleibt stumm, weil das Pult die anderen Kanäle nicht als stumm "
                    + "meldet";
        } else if (pending.others().stream()
                .allMatch(a -> confirmed.contains(a) && values.get(a) == 0f)) {
            PendingUnmute ready = pending;
            pending = null;
            // Der Kanal zuerst: Solange die Gruppe stumm ist, hört man ihn noch nicht.
            if (!Boolean.TRUE.equals(isOn(ready.keep()))
                    && !command(ready.keep(), 1, () -> mixer.setOn(ready.keep(), true))) {
                return;
            }
            setOn(ready.group(), true);
        } else {
            // Nicht auf die nächste Abfragerunde warten.
            for (String address : pending.others()) {
                try {
                    mixer.request(address);
                } catch (IOException ignored) {
                    // Ohne Antwort läuft die Frist ab und es erscheint eine Meldung.
                }
            }
        }
    }

    void setOn(String address, boolean on) {
        if (pending != null && (address.equals(pending.group()) || address.equals(pending.keep())
                || pending.others().contains(address))) {
            pending = null;
        }
        command(address, on ? 1 : 0, () -> mixer.setOn(address, on));
    }

    void setFader(String address, float level) {
        command(address, level, () -> mixer.setFader(address, level));
    }

    void goCue(int cue) {
        pending = null;
        command(Show.POSITION, cue, () -> mixer.goCue(cue));
    }

    /** Liefert, ob der Befehl abgeschickt wurde. */
    private boolean command(String address, float value, Command command) {
        try {
            command.send();
        } catch (IOException problem) {
            error = String.valueOf(problem.getMessage());
            return false;
        }
        error = "";
        values.put(address, value);
        confirmed.remove(address);
        ignoreUntil.put(address, clock.getAsLong() + SETTLE_TIME_MS);
        return true;
    }
}
