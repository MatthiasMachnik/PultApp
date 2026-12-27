package de.matthiasmachnik.pultapp;

import java.io.IOException;
import java.util.Map;

interface Mixer {
    /** Schaltet einen Kanal oder eine Gruppe ein (hörbar) oder aus (stumm). */
    void setOn(String address, boolean on) throws IOException;

    /** Stellt einen Fader. 0.0 ist zu, 0.75 ist 0 dB, 1.0 ist +10 dB. */
    void setFader(String address, float level) throws IOException;

    /** Ruft einen Cue der geladenen Show auf. Die Zählung beginnt bei 0. */
    void goCue(int cue) throws IOException;

    /** Fragt einen Wert ab. Ändert nichts am Pult. */
    void request(String address) throws IOException;

    /** Liefert die seit dem letzten Aufruf eingetroffenen Werte. Wartet nicht. */
    Map<String, Float> readReplies();

    void close();
}
