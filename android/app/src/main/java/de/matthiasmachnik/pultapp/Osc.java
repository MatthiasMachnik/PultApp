package de.matthiasmachnik.pultapp;

import java.io.ByteArrayOutputStream;
import java.nio.BufferUnderflowException;
import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;

/** Die wenigen OSC-Nachrichten, die das X32 braucht. */
final class Osc {
    private Osc() {}

    record Reply(String address, float value) {}

    /** Abfrage: nur die Adresse, ohne Wert. Ändert nichts am Pult. */
    static byte[] query(String address) {
        return padded(address);
    }

    static byte[] command(String address, int value) {
        return join(address, ",i", ByteBuffer.allocate(4).putInt(value).array());
    }

    static byte[] command(String address, float value) {
        return join(address, ",f", ByteBuffer.allocate(4).putFloat(value).array());
    }

    static byte[] command(String address, String value) {
        return join(address, ",s", padded(value));
    }

    /** Liest eine Antwort mit einer Zahl als erstem Wert, sonst null. */
    static Reply parse(byte[] data, int length) {
        ByteBuffer buffer = ByteBuffer.wrap(data, 0, length);
        String address = readText(buffer);
        String types = address == null ? null : readText(buffer);
        if (types == null || !address.startsWith("/")) return null;
        try {
            if (types.startsWith(",i")) return new Reply(address, buffer.getInt());
            if (types.startsWith(",f")) return new Reply(address, buffer.getFloat());
        } catch (BufferUnderflowException error) {
            return null;
        }
        return null;
    }

    private static String readText(ByteBuffer buffer) {
        int start = buffer.position();
        int end = start;
        while (end < buffer.limit() && buffer.get(end) != 0) end++;
        int next = start + ((end - start) / 4 + 1) * 4;
        if (end == buffer.limit() || next > buffer.limit()) return null;
        buffer.position(next);
        return new String(buffer.array(), start, end - start, StandardCharsets.UTF_8);
    }

    private static byte[] join(String address, String types, byte[] value) {
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        out.writeBytes(padded(address));
        out.writeBytes(padded(types));
        out.writeBytes(value);
        return out.toByteArray();
    }

    /** Text mit mindestens einem Nullbyte, aufgefüllt auf ein Vielfaches von 4. */
    private static byte[] padded(String text) {
        byte[] raw = text.getBytes(StandardCharsets.UTF_8);
        return java.util.Arrays.copyOf(raw, (raw.length / 4 + 1) * 4);
    }
}
