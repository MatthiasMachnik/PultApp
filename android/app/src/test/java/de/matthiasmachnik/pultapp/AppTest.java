package de.matthiasmachnik.pultapp;

import static org.junit.Assert.assertEquals;
import static org.junit.Assert.assertFalse;
import static org.junit.Assert.assertNotNull;
import static org.junit.Assert.assertThrows;
import static org.junit.Assert.assertTrue;

import android.app.AlertDialog;
import android.content.Context;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.os.Looper;
import android.view.MotionEvent;
import android.view.View;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.EditText;
import android.widget.TextView;
import java.io.File;
import java.io.FileOutputStream;
import java.io.IOException;
import java.net.InetAddress;
import java.net.ServerSocket;
import java.net.Socket;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.security.MessageDigest;
import java.time.Duration;
import java.util.ArrayList;
import java.util.HexFormat;
import java.util.List;
import java.util.Map;
import java.util.function.Predicate;
import org.junit.Test;
import org.junit.runner.RunWith;
import org.robolectric.Robolectric;
import org.robolectric.RobolectricTestRunner;
import org.robolectric.RuntimeEnvironment;
import org.robolectric.Shadows;
import org.robolectric.annotation.Config;
import org.robolectric.annotation.GraphicsMode;
import org.robolectric.shadows.ShadowAlertDialog;

/** Bedient die App in der Simulation. */
@RunWith(RobolectricTestRunner.class)
@Config(sdk = 36)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
public class AppTest {
    private MainActivity start() {
        MainActivity activity = Robolectric.buildActivity(MainActivity.class).setup().get();
        run(300);
        return activity;
    }

    private MainActivity startSimulation() {
        RuntimeEnvironment.getApplication().getSharedPreferences("settings", Context.MODE_PRIVATE)
                .edit().putBoolean("simulation", true).commit();
        return start();
    }

    private static void run(long millis) {
        Shadows.shadowOf(Looper.getMainLooper()).idleFor(Duration.ofMillis(millis));
    }

    private static <T extends View> List<T> find(View root, Class<T> type, Predicate<T> test) {
        List<T> result = new ArrayList<>();
        if (type.isInstance(root) && test.test(type.cast(root))) result.add(type.cast(root));
        if (root instanceof ViewGroup group) {
            for (int i = 0; i < group.getChildCount(); i++) {
                result.addAll(find(group.getChildAt(i), type, test));
            }
        }
        return result;
    }

    private static Button button(MainActivity activity, String text) {
        return find(activity.getWindow().getDecorView(), Button.class,
                button -> button.getText().toString().equals(text)).get(0);
    }

    private static void press(Button button) {
        button.performClick();
        run(50);
    }

    @Test public void firstStartAsksForIpAndStaysInSimulation() {
        MainActivity activity = start();
        AlertDialog dialog = ShadowAlertDialog.getLatestAlertDialog();
        EditText input = dialog.findViewById(R.id.ip);
        assertEquals("", input.getText().toString());
        assertTrue(activity.isSimulation());

        input.setText("300.1.1.1");
        dialog.getButton(AlertDialog.BUTTON_POSITIVE).performClick();
        run(50);
        assertTrue("Die Frage muss offen bleiben", dialog.isShowing());
        assertTrue(activity.isSimulation());

        // Nur dieser Rechner, nicht das echte Pult
        input.setText("127.0.0.1");
        dialog.getButton(AlertDialog.BUTTON_POSITIVE).performClick();
        run(50);
        assertFalse(dialog.isShowing());
        assertFalse(activity.isSimulation());
        assertEquals("127.0.0.1", activity
                .getSharedPreferences("settings", Context.MODE_PRIVATE).getString("ip", null));
    }

    @Test public void withoutIpItIsAlwaysASimulation() {
        MainActivity activity = startSimulation();
        activity.setSimulation(false);
        assertTrue(activity.isSimulation());
    }

    @Test public void mutingWorksEverywhere() {
        MainActivity activity = startSimulation();
        Button pulpit = button(activity, "Pult-Mikro AN");
        assertEquals(MainActivity.GREEN, pulpit.getTag());
        press(button(activity, "Pult"));
        assertTrue(pulpit.getText().toString().startsWith("Pult-Mikro STUMM"));
        press(pulpit);
        press(button(activity, "Gruppe"));
        assertEquals(MainActivity.ORANGE, pulpit.getTag());
        run(1500);
        // Der Kanalknopf im Tab schaltet weiterhin nur den Kanal.
        press(button(activity, "Pult"));
        assertEquals(MainActivity.RED, pulpit.getTag());
        // Rot und Gruppe stumm: Die anderen Kanäle gehen aus, dann gehen Kanal und Gruppe an.
        press(pulpit);
        assertEquals(MainActivity.RED, button(activity, "Prediger ?").getTag());
        assertEquals(MainActivity.RED, pulpit.getTag());
        run(1500);
        assertEquals(MainActivity.GREEN, pulpit.getTag());
        assertEquals(MainActivity.RED, button(activity, "Prediger").getTag());
        assertEquals(MainActivity.RED, button(activity, "Übersetzer").getTag());
        // Orange: Nur die Gruppe ist stumm.
        press(button(activity, "Gruppe"));
        assertEquals(MainActivity.ORANGE, pulpit.getTag());
        press(pulpit);
        run(1500);
        assertEquals(MainActivity.GREEN, pulpit.getTag());
    }

    @Test public void touchingAFaderDoesNotMoveIt() {
        MainActivity activity = startSimulation();
        press(button(activity, "Mikros"));
        FaderView fader =
                find(activity.getWindow().getDecorView(), FaderView.class, view -> true).get(0);
        layout(activity, 412, 915);
        assertTrue(find(activity.getWindow().getDecorView(), TextView.class,
                view -> view.getText().toString().equals("0.0 dB")).size() == 2);
        touch(fader, MotionEvent.ACTION_DOWN, fader.getHeight() - 5);
        touch(fader, MotionEvent.ACTION_UP, fader.getHeight() - 5);
        run(500);
        assertEquals(2, find(activity.getWindow().getDecorView(), TextView.class,
                view -> view.getText().toString().equals("0.0 dB")).size());
        touch(fader, MotionEvent.ACTION_DOWN, 100);
        touch(fader, MotionEvent.ACTION_MOVE, 200);
        touch(fader, MotionEvent.ACTION_MOVE, 300);
        touch(fader, MotionEvent.ACTION_UP, 300);
        run(1500);
        assertEquals(1, find(activity.getWindow().getDecorView(), TextView.class,
                view -> view.getText().toString().equals("0.0 dB")).size());
    }

    @Test public void doubleTapSetsAFaderToZeroDb() {
        MainActivity activity = startSimulation();
        List<Float> levels = new ArrayList<>();
        FaderView fader = new FaderView(activity, (level, finished) -> levels.add(level));
        fader.layout(0, 0, 200, 800);
        fader.setLevel(0.3f);
        doubleTap(fader); // gesperrt
        assertEquals(List.of(), levels);
        fader.setEnabled(true);
        tap(fader, 1000);
        tap(fader, 5000); // zu langsam für ein doppeltes Antippen
        assertEquals(List.of(), levels);
        doubleTap(fader);
        assertEquals(List.of(FaderView.ZERO_DB), levels);
    }

    private static void doubleTap(FaderView fader) {
        tap(fader, 10_000);
        tap(fader, 10_200);
    }

    private static void tap(FaderView fader, long time) {
        touch(fader, MotionEvent.ACTION_DOWN, 700, time);
        touch(fader, MotionEvent.ACTION_MOVE, 702, time + 20);
        touch(fader, MotionEvent.ACTION_UP, 702, time + 50);
    }

    private static void touch(View view, int action, float y) {
        touch(view, action, y, 0);
    }

    private static void touch(View view, int action, float y, long time) {
        MotionEvent event = MotionEvent.obtain(time, time, action, 10, y, 0);
        view.onTouchEvent(event);
        event.recycle();
    }

    @Test public void helpIsShown() {
        MainActivity activity = startSimulation();
        for (String file : new String[] {"bedienung.html", "verbindung.html"}) {
            activity.showHelp("Hilfe", file);
            TextView text = ShadowAlertDialog.getLatestAlertDialog()
                    .findViewById(android.R.id.message);
            assertTrue(text.getText().toString().contains("Pult"));
            assertFalse(text.getText().toString().contains("<"));
        }
    }

    @Test public void faderScaleMatchesTheX32() {
        assertEquals("-∞ dB", MainActivity.levelToText(0));
        assertEquals("0.0 dB", MainActivity.levelToText(0.75f));
        assertEquals("10.0 dB", MainActivity.levelToText(1));
        assertEquals("-10.0 dB", MainActivity.levelToText(0.5f));
    }

    @Test @Config(sdk = 36, qualifiers = "w412dp-h915dp-420dpi")
    public void phonePictures() throws IOException {
        pictures("handy");
    }

    @Test @Config(sdk = 36, qualifiers = "w1138dp-h712dp-land-320dpi")
    public void tabletPictures() throws IOException {
        pictures("tablet");
    }

    private void pictures(String name) throws IOException {
        MainActivity activity = startSimulation();
        var size = activity.getResources().getDisplayMetrics();
        for (String tab : new String[] {"Uhr", "Mikros", "Cue"}) {
            press(button(activity, tab));
            View root = layout(activity, size.widthPixels / size.density, size.heightPixels / size.density);
            Bitmap picture = Bitmap.createBitmap(
                    root.getWidth(), root.getHeight(), Bitmap.Config.ARGB_8888);
            root.draw(new Canvas(picture));
            File file = new File("build/pictures/" + name + "-" + tab.toLowerCase() + ".png");
            file.getParentFile().mkdirs();
            try (FileOutputStream out = new FileOutputStream(file)) {
                picture.compress(Bitmap.CompressFormat.PNG, 100, out);
            }
            for (Button shown : find(root, Button.class, View::isShown)) {
                if (shown.getLayout() == null) continue;
                assertEquals("Text abgeschnitten: " + shown.getText(), 1, shown.getLineCount());
                assertEquals(shown.getText().length(), shown.getLayout().getLineEnd(0));
            }
        }
    }

    private static View layout(MainActivity activity, float widthDp, float heightDp) {
        View root = activity.getWindow().getDecorView();
        float density = activity.getResources().getDisplayMetrics().density;
        int width = Math.round(widthDp * density);
        int height = Math.round(heightDp * density);
        root.measure(View.MeasureSpec.makeMeasureSpec(width, View.MeasureSpec.EXACTLY),
                View.MeasureSpec.makeMeasureSpec(height, View.MeasureSpec.EXACTLY));
        root.layout(0, 0, width, height);
        return root;
    }

    // Updates

    @Test public void updateIsFoundAndVerified() throws Exception {
        byte[] apk = "apk".repeat(50_000).getBytes(StandardCharsets.UTF_8);
        String hash = HexFormat.of().formatHex(MessageDigest.getInstance("SHA-256").digest(apk));
        ServerSocket server = new ServerSocket(0, 5, InetAddress.getByName("127.0.0.1"));
        String base = "http://127.0.0.1:" + server.getLocalPort();
        String json = "{\"version\": \"2.10.0\", \"notes\": \"Neu\", \"android\": {\"url\": \"" + base
                + "/app.apk\", \"sha256\": \"" + hash + "\", \"size\": " + apk.length + "}}";
        serve(server, Map.of(
                "/update.json", json.getBytes(StandardCharsets.UTF_8), "/app.apk", apk));
        File target = File.createTempFile("update", ".apk");
        try {
            Updater.Release release = Updater.findUpdate(base + "/update.json", "2.9.9");
            assertNotNull(release);
            assertEquals(null, Updater.findUpdate(base + "/update.json", "2.10.0"));
            Updater.download(release, target, percent -> { });
            assertEquals(apk.length, Files.size(target.toPath()));

            Updater.Release damaged = new Updater.Release(
                    "2.10.0", "", release.url(), "00", release.size());
            assertThrows(IOException.class,
                    () -> Updater.download(damaged, target, percent -> { }));
            assertFalse(target.exists());
            assertThrows(IOException.class,
                    () -> Updater.findUpdate("http://example.com/update.json", "1.0.0"));
            IOException missing = assertThrows(IOException.class,
                    () -> Updater.findUpdate(base + "/fehlt.json", "1.0.0"));
            assertTrue(missing.getMessage().contains("keine Fassung zum Herunterladen"));
        } finally {
            server.close();
        }
    }

    /** Kleiner Webserver, bis der Socket geschlossen wird. */
    private static void serve(ServerSocket server, Map<String, byte[]> files) {
        Thread thread = new Thread(() -> {
            while (true) {
                try (Socket client = server.accept()) {
                    byte[] request = new byte[4096];
                    int length = client.getInputStream().read(request);
                    String path = new String(request, 0, length, StandardCharsets.UTF_8)
                            .split(" ")[1];
                    byte[] data = files.getOrDefault(path, new byte[0]);
                    String status = files.containsKey(path) ? "200 OK" : "404 Not Found";
                    client.getOutputStream().write(("HTTP/1.1 " + status + "\r\nConnection: close\r\n"
                            + "Content-Length: " + data.length + "\r\n\r\n")
                            .getBytes(StandardCharsets.US_ASCII));
                    client.getOutputStream().write(data);
                } catch (IOException closed) {
                    return;
                }
            }
        });
        thread.setDaemon(true);
        thread.start();
    }
}
