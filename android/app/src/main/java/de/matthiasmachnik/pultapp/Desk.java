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

    interface Command {
        void send() throws IOException;
    }

    private final LongSupplier clock;
    private final List<String> addresses = Show.addresses();
    private final Map<String, Float> values = new HashMap<>();
    private final Set<String> confirmed = new HashSet<>();
    private final Map<String, Long> lastReply = new HashMap<>();
    private final Map<String, Long> ignoreUntil = new HashMap<>();
    private Mixer mixer;
    private String error = "";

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
        return addresses.stream().allMatch(this::isReachable);
    }

    /** Grund, warum der letzte Befehl nicht gesendet wurde, sonst leer. */
    String error() {
        return error;
    }

    void requestAll() {
        for (String address : addresses) {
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
            if (!addresses.contains(address) || !isValid(address, value)) return;
            lastReply.put(address, now);
            // Kurz nach einem Befehl zeigen Antworten noch den alten Zustand.
            if (now >= ignoreUntil.getOrDefault(address, Long.MIN_VALUE)) {
                values.put(address, value);
                confirmed.add(address);
            }
        });
    }

    private static boolean isValid(String address, float value) {
        if (address.endsWith("/on")) return value == 0 || value == 1;
        if (address.endsWith("/fader")) return value >= 0 && value <= 1;
        return true;
    }

    void setOn(String address, boolean on) {
        command(address, on ? 1 : 0, () -> mixer.setOn(address, on));
    }

    void setFader(String address, float level) {
        command(address, level, () -> mixer.setFader(address, level));
    }

    void goCue(int cue) {
        command(Show.POSITION, cue, () -> mixer.goCue(cue));
    }

    private void command(String address, float value, Command command) {
        try {
            command.send();
        } catch (IOException problem) {
            error = String.valueOf(problem.getMessage());
            return;
        }
        error = "";
        values.put(address, value);
        confirmed.remove(address);
        ignoreUntil.put(address, clock.getAsLong() + SETTLE_TIME_MS);
    }
}
