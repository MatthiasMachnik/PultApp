package de.matthiasmachnik.pultapp;

import java.util.HashMap;
import java.util.Map;

/** Spielt ein Pult nach und merkt sich die Befehle. Öffnet keine Verbindung. */
final class SimulatedMixer implements Mixer {
    private final Map<String, Float> values = new HashMap<>();
    private Map<String, Float> replies = new HashMap<>();

    SimulatedMixer() {
        values.put(Show.POSITION, 0f);
        values.put(Show.CONTROL, (float) Show.CONTROL_CUES);
    }

    @Override public void setOn(String address, boolean on) {
        values.put(address, on ? 1f : 0f);
    }

    @Override public void setFader(String address, float level) {
        values.put(address, level);
    }

    @Override public void goCue(int cue) {
        values.put(Show.POSITION, (float) cue);
    }

    @Override public void request(String address) {
        Float value = values.get(address);
        replies.put(address, value != null ? value
                : address.endsWith("/fader") || address.endsWith("/level") ? 0.75f : 1f);
    }

    @Override public Map<String, Float> readReplies() {
        Map<String, Float> result = replies;
        replies = new HashMap<>();
        return result;
    }

    @Override public void close() {}
}
