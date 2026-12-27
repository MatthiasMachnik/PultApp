package de.matthiasmachnik.pultapp;

import java.io.IOException;
import java.net.DatagramSocket;
import java.net.InetSocketAddress;
import java.net.SocketAddress;
import java.nio.ByteBuffer;
import java.nio.channels.DatagramChannel;
import java.util.HashMap;
import java.util.Map;

/**
 * Verbindung zum Behringer X32 (OSC über UDP).
 *
 * <p>Nur diese Klasse sendet an das Pult, und nur in {@link #transmit}. Das Anlegen sendet nichts.
 */
final class OscMixer implements Mixer {
    /** Legt den Socket auf das WLAN, denn mobile Daten erreichen das Pult nicht. */
    interface Binder {
        void bind(DatagramSocket socket) throws IOException;
    }

    /** Obergrenze je Aufruf, damit eine Paketflut die Oberfläche nicht blockiert. */
    private static final int MAX_PACKETS_PER_READ = 100;

    private final InetSocketAddress target;
    private final Binder binder;
    private final ByteBuffer buffer = ByteBuffer.allocate(65535);
    private DatagramChannel channel;

    /** {@code ip} muss eine Zahlenadresse sein, damit keine Namensauflösung wartet. */
    OscMixer(String ip, int port, Binder binder) {
        this.target = new InetSocketAddress(ip, port);
        this.binder = binder;
    }

    @Override public void setOn(String address, boolean on) throws IOException {
        transmit(Osc.command(address, on ? "ON" : "OFF"));
    }

    @Override public void setFader(String address, float level) throws IOException {
        transmit(Osc.command(address, level));
    }

    @Override public void goCue(int cue) throws IOException {
        transmit(Osc.command("/-action/gocue", cue));
    }

    @Override public void request(String address) throws IOException {
        transmit(Osc.query(address));
    }

    @Override public Map<String, Float> readReplies() {
        Map<String, Float> replies = new HashMap<>();
        if (channel == null) return replies;
        try {
            for (int i = 0; i < MAX_PACKETS_PER_READ; i++) {
                buffer.clear();
                SocketAddress sender = channel.receive(buffer);
                if (sender == null) break;
                if (!target.equals(sender)) continue;
                Osc.Reply reply = Osc.parse(buffer.array(), buffer.position());
                if (reply != null) replies.put(reply.address(), reply.value());
            }
        } catch (IOException error) {
            // Ein gestörter Socket wird beim nächsten Senden neu geöffnet.
            close();
        }
        return replies;
    }

    /** Verwirft den Socket, zum Beispiel nach einem WLAN-Wechsel. */
    @Override public void close() {
        if (channel == null) return;
        try {
            channel.close();
        } catch (IOException ignored) {
            // Der Socket wird ohnehin nicht mehr gebraucht.
        }
        channel = null;
    }

    private void transmit(byte[] data) throws IOException {
        try {
            if (channel == null) {
                channel = DatagramChannel.open();
                channel.configureBlocking(false);
                binder.bind(channel.socket());
            }
            if (channel.send(ByteBuffer.wrap(data), target) != data.length) {
                throw new IOException("Das Netzwerk ist überlastet");
            }
        } catch (IOException error) {
            close();
            throw error;
        }
    }
}
