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
        for (String tab : new String[] {
            "Uhr", "Mikros", "Cue", "Monitor\nPult", "Monitor\nKeyb", "Monitor\nKey2"}) {
            press(button(activity, tab));
            View root = layout(activity, size.widthPixels / size.density, size.heightPixels / size.density);
            Bitmap picture = Bitmap.createBitmap(
                    root.getWidth(), root.getHeight(), Bitmap.Config.ARGB_8888);
            root.draw(new Canvas(picture));
            File file = new File("build/pictures/" + name + "-" + tab.toLowerCase().replace('\n', '-') + ".png");
            file.getParentFile().mkdirs();
            try (FileOutputStream out = new FileOutputStream(file)) {
                picture.compress(Bitmap.CompressFormat.PNG, 100, out);
            }
            if (tab.equals("Uhr")) configPicture(activity, name, size);
            for (Button shown : find(root, Button.class, View::isShown)) {
                if (shown.getLayout() == null) continue;
                int lines = shown.getText().toString().contains("\n") ? 2 : 1;
                assertEquals("Text abgeschnitten: " + shown.getText(), lines, shown.getLineCount());
                assertEquals(shown.getText().length(), shown.getLayout().getLineEnd(lines - 1));
            }
        }
    }

    private void configPicture(MainActivity activity, String name,
            android.util.DisplayMetrics size) throws IOException {
        activity.editConfig();
        AlertDialog dialog = ShadowAlertDialog.getLatestAlertDialog();
        View root = dialog.getWindow().getDecorView();
        int width = Math.min(size.widthPixels, Math.round(560 * size.density));
        root.measure(View.MeasureSpec.makeMeasureSpec(width, View.MeasureSpec.EXACTLY),
                View.MeasureSpec.makeMeasureSpec(size.heightPixels, View.MeasureSpec.AT_MOST));
        root.layout(0, 0, root.getMeasuredWidth(), root.getMeasuredHeight());
        Bitmap picture = Bitmap.createBitmap(
                root.getWidth(), root.getHeight(), Bitmap.Config.ARGB_8888);
        root.draw(new Canvas(picture));
        File file = new File("build/pictures/" + name + "-konfiguration.png");
        file.getParentFile().mkdirs();
        try (FileOutputStream out = new FileOutputStream(file)) {
            picture.compress(Bitmap.CompressFormat.PNG, 100, out);
        }
        dialog.dismiss();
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

    // Monitore

    private static List<Button> choosers(MainActivity activity) {
        return find(activity.getWindow().getDecorView(), Button.class,
                view -> view.isShown() && "Kanal wählen".contentEquals(
                        String.valueOf(view.getTooltipText())));
    }

    @Test public void choosingAChannelIsSavedAndOnlyChangesTheView() {
        MainActivity activity = startSimulation();
        press(button(activity, "Monitor\nKeyb"));
        run(300);
        List<Button> choosers = choosers(activity);
        assertEquals("vier Kanäle und ein leerer Platz", 5, choosers.size());
        assertEquals("Gesangleiter", choosers.get(3).getText().toString());
        assertEquals("+ Kanal", choosers.get(4).getText().toString());

        choosers.get(4).performClick();
        android.widget.PopupMenu popup = org.robolectric.shadows.ShadowPopupMenu.getLatestPopupMenu();
        assertFalse("Pult ist schon gewählt", popup.getMenu().getItem(1).isEnabled());
        assertTrue(popup.getMenu().getItem(11).isEnabled());
        assertEquals("Bass", popup.getMenu().getItem(11).getTitle().toString());
        choose(popup, 11);
        assertEquals("Bass", choosers.get(4).getText().toString());
        assertEquals(6, choosers(activity).size());
        assertEquals("1-2-3-4-11-0-0-0-0-0-0-0-0-0-0-0", activity
                .getSharedPreferences("settings", Context.MODE_PRIVATE)
                .getString("monitor bus 11", null));

        choosers.get(0).performClick();
        choose(org.robolectric.shadows.ShadowPopupMenu.getLatestPopupMenu(), 0);
        assertEquals(5, choosers(activity).size());
        assertEquals("Prediger", choosers.get(0).getText().toString());
        assertEquals("Bass", choosers.get(3).getText().toString());

        MainActivity restarted = start();
        press(button(restarted, "Monitor\nKeyb"));
        assertEquals(5, choosers(restarted).size());
        assertEquals("Bass", choosers(restarted).get(3).getText().toString());
        // Bei 16 Kanälen gibt es keinen leeren Platz mehr.
        for (int slot = 4; slot < 16; slot++) {
            choosers(restarted).get(slot).performClick();
            choose(org.robolectric.shadows.ShadowPopupMenu.getLatestPopupMenu(), slot + 9);
        }
        assertEquals(16, choosers(restarted).size());
        assertEquals("Kanal 23", choosers(restarted).get(14).getText().toString());
    }

    private static void choose(android.widget.PopupMenu popup, int position) {
        popup.getMenu().performIdentifierAction(position, 0);
        run(300);
    }

    @Test public void monitorFaderAndMuteWork() {
        MainActivity activity = startSimulation();
        press(button(activity, "Monitor\nPult"));
        run(300);
        layout(activity, 412, 915);
        View root = activity.getWindow().getDecorView();
        List<FaderView> faders = find(root, FaderView.class, View::isShown);
        assertEquals("Summe, acht Kanäle und ein leerer Platz", 10, faders.size());
        assertTrue(faders.get(8).isEnabled());
        assertFalse("leerer Platz", faders.get(9).isEnabled());
        assertTrue("Summe", faders.get(0).isEnabled());
        FaderView fader = faders.get(1);
        touch(fader, MotionEvent.ACTION_DOWN, 100);
        touch(fader, MotionEvent.ACTION_MOVE, 200);
        touch(fader, MotionEvent.ACTION_MOVE, 300);
        touch(fader, MotionEvent.ACTION_UP, 300);
        run(1500);
        assertEquals(8, find(root, TextView.class, view -> view.isShown()
                && view.getText().toString().equals("0.0 dB")).size());

        List<Button> on = find(root, Button.class,
                view -> view.isShown() && view.getText().toString().equals("an"));
        assertEquals(9, on.size());
        press(on.get(0));
        run(1500);
        assertEquals("stumm", on.get(0).getText().toString());
        assertEquals("an", on.get(1).getText().toString());
    }

    // Konfiguration

    private static List<Button> dialogButtons(AlertDialog dialog, String tooltip) {
        return find(dialog.getWindow().getDecorView(), Button.class,
                view -> tooltip.contentEquals(String.valueOf(view.getTooltipText())));
    }

    private static void pick(Button chooser, int number) {
        chooser.performClick();
        android.widget.PopupMenu popup =
                org.robolectric.shadows.ShadowPopupMenu.getLatestPopupMenu();
        popup.getMenu().performIdentifierAction(number, 0);
        run(50);
    }

    @Test public void pulpitMonitorMovesToTheFrontOnce() {
        android.content.SharedPreferences settings = RuntimeEnvironment
                .getApplication().getSharedPreferences("order", 0);
        assertEquals(12, Show.MONITORS.get(0).bus());
        assertEquals(Show.MONITORS, LayoutStore.load(settings).monitors());
        List<Show.Monitor> old = List.of(new Show.Monitor("Klavier", 11),
                new Show.Monitor("Monitor Pult", 12), new Show.Monitor("Monitor Key2", 13));
        Show.Layout layout = new Show.Layout(Show.PREACHER, Show.VOCALS, old);
        LayoutStore.save(settings, layout);
        assertEquals("selbst gewählt", old, LayoutStore.load(settings).monitors());
        settings.edit().remove("monitor order").apply();
        assertEquals(List.of(old.get(1), old.get(0), old.get(2)),
                LayoutStore.load(settings).monitors());
    }

    @Test public void configurationIsAppliedAndSaved() {
        MainActivity activity = startSimulation();
        press(button(activity, "Monitor\nKey2"));
        activity.editConfig();
        AlertDialog dialog = ShadowAlertDialog.getLatestAlertDialog();
        List<Button> mics = dialogButtons(dialog, "Mikro wählen");
        List<Button> buses = dialogButtons(dialog, "Bus wählen");
        assertEquals(12, mics.size());
        assertEquals("Rot", mics.get(8).getText().toString());
        pick(mics.get(8), 25);
        pick(buses.get(2), 14);
        EditText name = find(dialog.getWindow().getDecorView(), EditText.class, view -> true).get(3);
        assertEquals("Bus 14", name.getText().toString());
        name.setText("Monitor Chor");
        EditText ip = dialog.findViewById(R.id.ip);
        ip.setText("300.1.1.1");
        dialog.getButton(AlertDialog.BUTTON_POSITIVE).performClick();
        assertTrue("Die Seite muss offen bleiben", dialog.isShowing());
        ip.setText("");
        dialog.getButton(AlertDialog.BUTTON_POSITIVE).performClick();
        run(300);
        assertFalse(dialog.isShowing());

        assertTrue(activity.isSimulation());
        assertEquals(1, choosers(activity).size());
        assertEquals("+ Kanal", choosers(activity).get(0).getText().toString());
        press(button(activity, "Mikros"));
        run(1200);
        assertEquals(1, find(activity.getWindow().getDecorView(), Button.class,
                view -> view.isShown() && view.getText().toString().equals("Gast")).size());

        MainActivity restarted = start();
        button(restarted, "Monitor\nChor");
        restarted.editConfig();
        dialog = ShadowAlertDialog.getLatestAlertDialog();
        dialog.getButton(AlertDialog.BUTTON_NEUTRAL).performClick();
        dialog.getButton(AlertDialog.BUTTON_POSITIVE).performClick();
        run(300);
        button(restarted, "Monitor\nKey2");
        button(restarted, "Rot");
    }

    @Test public void invalidConfigurationFallsBackToTheDefaults() {
        var settings = RuntimeEnvironment.getApplication()
                .getSharedPreferences("settings", Context.MODE_PRIVATE);
        assertEquals(Show.DEFAULT, LayoutStore.load(settings));
        settings.edit().putString("mics dca 1", "4-0-0-0-0-0")
                .putInt("monitor tab 1 bus", 12).commit();
        assertEquals(Show.DEFAULT, LayoutStore.load(settings));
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
