package de.matthiasmachnik.pultapp;

import static org.junit.Assert.assertArrayEquals;
import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertNull;
import static org.junit.Assert.assertThrows;
import static org.junit.Assert.assertTrue;

import java.net.DatagramPacket;
import java.net.DatagramSocket;
import java.net.InetAddress;
import java.net.SocketTimeoutException;
import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.regex.Pattern;
import java.util.stream.Collectors;
import org.junit.After;
import org.junit.Before;
import org.junit.Test;

/** Prüft die Verbindung an einem simulierten X32 auf diesem Rechner (127.0.0.1). */
public class MixerTest {
    private static final String PULPIT = "/ch/01/mix/on";

    private DatagramSocket x32;
    private DatagramPacket last;
    private Desk desk;
    private long now = 10_000;
    private final Map<String, Object> values = new HashMap<>();

    @Before public void start() throws Exception {
        x32 = new DatagramSocket(0, InetAddress.getByName("127.0.0.1"));
        x32.setSoTimeout(500);
        for (String address : Show.DEFAULT.addresses()) {
            values.put(address, address.endsWith("/fader") ? (Object) 0.5f : (Object) 1);
        }
        values.put(Show.POSITION, 3);
        values.put(Show.CONTROL, 0);
        desk = new Desk(new OscMixer("127.0.0.1", x32.getLocalPort(), socket -> { }), () -> now);
    }

    @After public void stop() {
        desk.reconnect();
        x32.close();
    }

    private byte[] receive() throws Exception {
        last = new DatagramPacket(new byte[1024], 1024);
        x32.receive(last);
        return java.util.Arrays.copyOf(last.getData(), last.getLength());
    }

    private void answerQueries() throws Exception {
        desk.requestAll();
        for (int i = 0; i < Show.DEFAULT.addresses().size(); i++) {
            byte[] query = receive();
            String address = new String(query, StandardCharsets.UTF_8).trim();
            assertFalse("Abfrage darf keinen Wert enthalten", address.contains(","));
            Object value = values.get(address);
            byte[] reply = value instanceof Float level
                    ? Osc.command(address, level) : Osc.command(address, (int) value);
            x32.send(new DatagramPacket(reply, reply.length, last.getSocketAddress()));
        }
        Thread.sleep(50);
        desk.readReplies();
    }

    @Test public void messagesMatchTheDesktopVersion() {
        assertArrayEquals("/ch/01/mix/on\0\0\0,s\0\0OFF\0".getBytes(StandardCharsets.US_ASCII),
                Osc.command(PULPIT, "OFF"));
        assertArrayEquals("/ch/01/mix/on\0\0\0".getBytes(StandardCharsets.US_ASCII),
                Osc.query(PULPIT));
        assertArrayEquals(ByteBuffer.allocate(24).put("/dca/1/fader\0\0\0\0,f\0\0"
                .getBytes(StandardCharsets.US_ASCII)).putFloat(0.75f).array(),
                Osc.command("/dca/1/fader", 0.75f));
        assertArrayEquals(ByteBuffer.allocate(24).put("/-action/gocue\0\0,i\0\0"
                .getBytes(StandardCharsets.US_ASCII)).putInt(5).array(),
                Osc.command("/-action/gocue", 5));
    }

    @Test public void brokenRepliesAreIgnored() {
        for (String text : new String[] {"", "/a", "/a\0\0", "/a\0\0,i\0\0", "/a\0\0,s\0\0ON\0\0"}) {
            byte[] data = text.getBytes(StandardCharsets.US_ASCII);
            assertNull(Osc.parse(data, data.length));
        }
    }

    @Test public void creatingSendsNothing() throws Exception {
        try {
            receive();
        } catch (SocketTimeoutException expected) {
            return;
        }
        throw new AssertionError("Es wurde etwas gesendet");
    }

    @Test public void showsStateOfTheMixer() throws Exception {
        values.put(PULPIT, 0);
        answerQueries();
        assertEquals(false, desk.isOn(PULPIT));
        assertEquals(true, desk.isOn("/ch/02/mix/on"));
        assertEquals(0.5f, desk.value("/dca/1/fader"), 0);
        assertEquals(3f, desk.value(Show.POSITION), 0);
        assertTrue(desk.allReachable());
        now += Desk.REPLY_TIMEOUT_MS + 1;
        assertFalse(desk.isConfirmed(PULPIT));
    }

    @Test public void commandIsSentOnceAndOldRepliesAreIgnored() throws Exception {
        answerQueries();
        desk.setOn(PULPIT, false);
        assertArrayEquals(Osc.command(PULPIT, "OFF"), receive());
        assertEquals(false, desk.isOn(PULPIT));
        assertFalse(desk.isConfirmed(PULPIT));
        answerQueries(); // noch der alte Zustand
        assertEquals(false, desk.isOn(PULPIT));
        now += Desk.SETTLE_TIME_MS;
        values.put(PULPIT, 0);
        answerQueries();
        assertTrue(desk.isConfirmed(PULPIT));
    }

    private void clickOrange() throws Exception {
        values.put("/dca/1/on", 0);
        answerQueries();
        desk.unmuteGroupFor(Show.PREACHER, Show.PULPIT);
        assertArrayEquals(Osc.command("/ch/02/mix/on", "OFF"), receive());
        assertArrayEquals(Osc.command("/ch/03/mix/on", "OFF"), receive());
        now += Desk.SETTLE_TIME_MS;
    }

    @Test public void groupIsUnmutedAfterConfirmation() throws Exception {
        clickOrange();
        values.put("/ch/02/mix/on", 0);
        values.put("/ch/03/mix/on", 0);
        answerQueries();
        assertArrayEquals(Osc.command("/dca/1/on", "ON"), receive());
        assertEquals(true, desk.isOn(PULPIT));
        assertEquals("", desk.error());
    }

    @Test public void mutedChannelIsUnmutedBeforeItsGroup() throws Exception {
        values.put(PULPIT, 0);
        clickOrange();
        values.put("/ch/02/mix/on", 0);
        values.put("/ch/03/mix/on", 0);
        answerQueries();
        assertArrayEquals(Osc.command(PULPIT, "ON"), receive());
        assertArrayEquals(Osc.command("/dca/1/on", "ON"), receive());
    }

    @Test public void groupStaysMutedIfAMuteIsLost() throws Exception {
        clickOrange();
        values.put("/ch/02/mix/on", 0);
        answerQueries();
        assertArrayEquals(Osc.query("/ch/02/mix/on"), receive());
        assertArrayEquals(Osc.query("/ch/03/mix/on"), receive());
        now += Desk.UNMUTE_TIMEOUT_MS;
        values.put("/ch/03/mix/on", 0); // zu spät
        answerQueries();
        assertEquals(false, desk.isOn("/dca/1/on"));
        assertTrue(desk.error().contains("Gruppe bleibt stumm"));
        assertThrows(SocketTimeoutException.class, this::receive);
    }

    @Test public void failedCommandChangesNothing() {
        Desk broken = new Desk(new OscMixer("127.0.0.1", x32.getLocalPort(), socket -> {
            throw new java.io.IOException("Kein WLAN");
        }), () -> now);
        broken.setOn(PULPIT, false);
        assertNull(broken.isOn(PULPIT));
        assertEquals("Kein WLAN", broken.error());
    }

    @Test public void layoutMatchesDesktopVersion() throws Exception {
        String python = new String(
                Files.readAllBytes(Path.of("../../pultapp/show.py")), StandardCharsets.UTF_8);
        assertEquals(find(python, "Channel\\(\"([^\"]+)\", (\\d+)\\)"),
                java.util.stream.Stream.of(Show.PREACHER, Show.VOCALS)
                        .flatMap(group -> group.channels().stream())
                        .collect(Collectors.toMap(Show.Channel::name, Show.Channel::number)));
        assertEquals(find(python, "Group\\(\"([^\"]+)\", (\\d+)"),
                java.util.stream.Stream.of(Show.PREACHER, Show.VOCALS, Show.STREAM)
                        .collect(Collectors.toMap(Show.Group::name, Show.Group::dca)));
        Map<Integer, String> cues = names(python, "CUES");
        assertEquals(9, cues.size());
        assertEquals(cues, Show.CUES);

        Map<Integer, String> channels = names(python, "CHANNEL_NAMES");
        assertEquals(23, channels.size());
        for (int number = 1; number <= Show.CHANNEL_COUNT; number++) {
            assertEquals(channels.getOrDefault(number, "Kanal " + number),
                    Show.channelName(number));
        }
        assertEquals(find(python, "Monitor\\(\"([^\"]+)\", (\\d+)\\)"),
                Show.MONITORS.stream()
                        .collect(Collectors.toMap(Show.Monitor::name, Show.Monitor::bus)));
        Map<Integer, List<Integer>> selections = new HashMap<>();
        Pattern.compile("(\\d+): \\(([\\d, ]+)\\)").matcher(python).results()
                .forEach(match -> selections.put(Integer.valueOf(match.group(1)),
                        java.util.Arrays.stream(match.group(2).split(", "))
                                .map(Integer::valueOf).toList()));
        assertEquals(selections, Show.MONITOR_CHANNELS);
        String dcas = python.split("BUS_DCAS = \\{")[1].split("}")[0];
        assertEquals(find(dcas, "(\\d+): (\\d+)"), Show.BUS_DCAS.entrySet().stream()
                .collect(Collectors.toMap(e -> e.getKey().toString(), Map.Entry::getValue)));
    }

    private static Map<Integer, String> names(String python, String table) {
        String text = python.split("\n" + table + " = \\{")[1].split("\n}")[0];
        Map<Integer, String> result = new HashMap<>();
        Pattern.compile("(\\d+): \"([^\"]+)\"").matcher(text).results()
                .forEach(match -> result.put(Integer.valueOf(match.group(1)), match.group(2)));
        return result;
    }

    @Test public void onlyTheVisibleMonitorIsQueried() throws Exception {
        Show.Monitor monitor = Show.MONITORS.get(1);
        int[] channels = new int[Show.MONITOR_SLOTS];
        channels[2] = 5;
        List<String> wanted = List.of("/bus/12/mix/on", "/bus/12/mix/fader", "/dca/7/on",
                "/ch/05/mix/12/level", "/ch/05/mix/12/on", "/ch/05/mix/11/type");
        assertEquals(wanted, monitor.addresses(channels));
        desk.watch(monitor.addresses(channels));
        for (String address : wanted) {
            assertArrayEquals(Osc.query(address), receive());
            byte[] reply = address.endsWith("/type") ? Osc.command(address, 4)
                    : Osc.command(address, address.endsWith("/on") ? 1f : 0.5f);
            x32.send(new DatagramPacket(reply, reply.length, last.getSocketAddress()));
        }
        Thread.sleep(50);
        desk.readReplies();
        assertEquals(0.5f, desk.value("/ch/05/mix/12/level"), 0);

        // Der Abgriff ist bekannt und wird nicht noch einmal abgefragt.
        desk.requestAll();
        for (int i = 0; i < Show.DEFAULT.addresses().size(); i++) receive();
        for (String address : wanted.subList(0, 5)) {
            assertArrayEquals(Osc.query(address), receive());
        }
        assertThrows(SocketTimeoutException.class, this::receive);

        desk.setFader("/ch/05/mix/12/level", 0.25f);
        assertArrayEquals(Osc.command("/ch/05/mix/12/level", 0.25f), receive());
        desk.watch(List.of());
        desk.requestAll();
        for (int i = 0; i < Show.DEFAULT.addresses().size(); i++) receive();
        assertThrows(SocketTimeoutException.class, this::receive);
    }

    @Test public void hiddenMicsAreStillMutedBeforeTheGroupOpens() throws Exception {
        Show.Layout layout = new Show.Layout(
                Show.group(Show.PREACHER, new int[] {1, 25}), Show.VOCALS, Show.MONITORS);
        assertTrue(layout.addresses().containsAll(
                List.of("/ch/02/mix/on", "/ch/03/mix/on", "/ch/25/mix/on")));
        desk.setAddresses(layout.addresses());
        desk.unmuteGroupFor(layout.pulpitGroup(), Show.PULPIT);
        for (int number : new int[] {2, 3, 25}) {
            assertArrayEquals(Osc.command(new Show.Channel("", number).address(), "OFF"),
                    receive());
        }
    }

    @Test public void savedSelectionIsChecked() {
        Show.Monitor monitor = Show.MONITORS.get(0);
        int[] usual = {1, 2, 3, 4, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0};
        for (String bad : new String[] {"", "x", "1-2", "1-1-0-0-0-0-0-0-0-0-0-0-0-0-0-0",
            "33-0-0-0-0-0-0-0-0-0-0-0-0-0-0-0"}) {
            assertArrayEquals(usual, monitor.parse(bad));
        }
        assertArrayEquals(new int[] {0, 7, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 32},
                monitor.parse("0-7-0-0-0-0-0-0-0-0-0-0-0-0-0-32"));
    }

    private static Map<String, Integer> find(String text, String pattern) {
        return Pattern.compile(pattern).matcher(text).results().collect(
                Collectors.toMap(m -> m.group(1), m -> Integer.valueOf(m.group(2))));
    }
}
