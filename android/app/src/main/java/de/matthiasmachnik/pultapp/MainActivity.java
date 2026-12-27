package de.matthiasmachnik.pultapp;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.content.SharedPreferences;
import android.graphics.Insets;
import android.graphics.drawable.GradientDrawable;
import android.net.ConnectivityManager;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.net.NetworkRequest;
import android.net.Uri;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.StrictMode;
import android.os.SystemClock;
import android.provider.Settings;
import android.text.Html;
import android.text.InputType;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowInsets;
import android.view.WindowManager;
import android.widget.Button;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.PopupMenu;
import android.widget.ScrollView;
import android.widget.TextView;
import java.io.IOException;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;

public final class MainActivity extends Activity implements Updater.Listener {
    static final int GREEN = 0xFF008000;
    static final int RED = 0xFFFF0000;
    static final int ORANGE = 0xFFB35900;
    static final int GRAY = 0xFF808080;
    private static final int FRAME = 0xFF2ECC40;
    private static final int PLAIN = 0xFF4A4A4A;
    private static final int ACCENT = 0xFF2A82DA;

    private static final int PORT = 10023;
    private static final long QUERY_INTERVAL_MS = 1000;
    private static final long READ_INTERVAL_MS = 100;
    private static final long FADER_SEND_INTERVAL_MS = 50;
    private static final String NOT_CONFIRMED = "Zustand vom Pult nicht bestätigt";

    private final Handler handler = new Handler(Looper.getMainLooper());
    private final List<Runnable> refreshers = new ArrayList<>();
    private final List<Button> tabs = new ArrayList<>();
    private final List<View> pages = new ArrayList<>();

    private SharedPreferences settings;
    private ConnectivityManager connectivity;
    private volatile Network wifi;
    private Desk desk;
    private Updater updater;
    private Updater.Release release;
    private boolean quietCheck;
    private TextView title;
    private TextView message;
    private Button updateButton;

    private final Runnable queryLoop = new Runnable() {
        @Override public void run() {
            desk.requestAll();
            handler.postDelayed(this, QUERY_INTERVAL_MS);
        }
    };
    private final Runnable readLoop = new Runnable() {
        @Override public void run() {
            desk.readReplies();
            refresh();
            handler.postDelayed(this, READ_INTERVAL_MS);
        }
    };
    private final ConnectivityManager.NetworkCallback wifiCallback =
            new ConnectivityManager.NetworkCallback() {
                @Override public void onAvailable(Network network) {
                    wifi = network;
                    handler.post(() -> desk.reconnect());
                }

                @Override public void onLost(Network network) {
                    if (network.equals(wifi)) wifi = null;
                    handler.post(() -> desk.reconnect());
                }
            };

    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        // Die UDP-Pakete an das Pult warten auf nichts. Alles andere läuft im Hintergrund.
        StrictMode.setThreadPolicy(
                new StrictMode.ThreadPolicy.Builder(StrictMode.getThreadPolicy())
                        .permitNetwork().build());
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);

        settings = getSharedPreferences("settings", MODE_PRIVATE);
        connectivity = getSystemService(ConnectivityManager.class);
        desk = new Desk(createMixer(), SystemClock::elapsedRealtime);
        updater = new Updater(this, this);
        setContentView(createContent());
        selectTab(0);
        updateTitle();
        refresh();
        if (!settings.contains("simulation")) askForMode();
        quietCheck = true;
        updater.check();
    }

    @Override protected void onStart() {
        super.onStart();
        connectivity.registerNetworkCallback(
                new NetworkRequest.Builder()
                        .addTransportType(NetworkCapabilities.TRANSPORT_WIFI)
                        // Auch ein WLAN ohne Internet führt zum Pult.
                        .removeCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET)
                        .build(),
                wifiCallback);
        handler.post(queryLoop);
        handler.post(readLoop);
    }

    /** Im Hintergrund sendet die App nichts. */
    @Override protected void onStop() {
        handler.removeCallbacks(queryLoop);
        handler.removeCallbacks(readLoop);
        desk.cancelUnmute();
        connectivity.unregisterNetworkCallback(wifiCallback);
        super.onStop();
    }

    @Override protected void onDestroy() {
        updater.close();
        desk.reconnect();
        super.onDestroy();
    }

    // Verbindung

    /** Bis man sich ausdrücklich für das echte Pult entscheidet, gilt die Simulation. */
    boolean isSimulation() {
        return settings.getBoolean("simulation", true) || !isValidIp(settings.getString("ip", ""));
    }

    private Mixer createMixer() {
        String ip = settings.getString("ip", "");
        // Ohne eingetragene Adresse sendet die App nichts.
        if (isSimulation()) return new SimulatedMixer();
        return new OscMixer(ip, PORT, socket -> {
            Network network = wifi;
            if (network != null) network.bindSocket(socket);
        });
    }

    /** Fragt beim ersten Öffnen nach dem Pult. Bis zur Antwort sendet die App nichts. */
    private void askForMode() {
        askForIp("Mischpult verbinden", "Welche IP-Adresse hat das Mischpult? Sie wird nur auf "
                + "diesem Gerät gespeichert. Nach dem Verbinden wirkt jeder Knopf sofort.\n\n"
                + "In der Simulation geht nichts an das Pult.",
                "Verbinden", () -> setSimulation(false),
                "Simulation", () -> setSimulation(true));
    }

    void setSimulation(boolean simulation) {
        settings.edit().putBoolean("simulation", simulation).apply();
        desk.setMixer(createMixer());
        updateTitle();
        refresh();
    }

    private void editIp() {
        askForIp("IP-Adresse des Mischpults", "Sie wird nur auf diesem Gerät gespeichert.",
                "Speichern", () -> desk.setMixer(createMixer()), "Abbrechen", () -> { });
    }

    private void askForIp(String heading, String text, String yes, Runnable saved,
            String no, Runnable declined) {
        EditText input = new EditText(this);
        input.setId(R.id.ip);
        input.setHint("IP-Adresse");
        input.setInputType(InputType.TYPE_CLASS_PHONE);
        input.setSingleLine(true);
        input.setText(settings.getString("ip", ""));
        AlertDialog dialog = new AlertDialog.Builder(this)
                .setTitle(heading)
                .setMessage(text)
                .setView(input)
                .setPositiveButton(yes, null)
                .setNegativeButton(no, (d, which) -> declined.run())
                .setCancelable(false)
                .show();
        // Bei einer ungültigen Adresse bleibt die Frage offen.
        dialog.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener(view -> {
            String ip = input.getText().toString().trim();
            if (!isValidIp(ip)) {
                input.setError("Das ist keine gültige IP-Adresse");
                return;
            }
            settings.edit().putString("ip", ip).apply();
            dialog.dismiss();
            saved.run();
        });
    }

    static boolean isValidIp(String text) {
        String part = "(25[0-5]|2[0-4]\\d|1\\d\\d|[1-9]?\\d)";
        return text.matches(part + "(\\." + part + "){3}") && !text.equals("0.0.0.0");
    }

    // Oberfläche

    private View createContent() {
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(getColor(R.color.background));
        root.setOnApplyWindowInsetsListener((view, insets) -> {
            Insets bars = insets.getInsets(
                    WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout());
            view.setPadding(bars.left + dp(8), bars.top + dp(4),
                    bars.right + dp(8), bars.bottom + dp(8));
            return insets;
        });

        LinearLayout header = new LinearLayout(this);
        header.setGravity(Gravity.CENTER_VERTICAL);
        title = label("", 18);
        header.addView(title, new LinearLayout.LayoutParams(0, dp(48), 1));
        updateButton = button("", 14);
        paint(updateButton, ACCENT, 0);
        updateButton.setVisibility(View.GONE);
        updateButton.setOnClickListener(view -> offerUpdate());
        header.addView(updateButton, new LinearLayout.LayoutParams(-2, dp(44)));
        Button menu = button("⋮", 24);
        menu.setContentDescription("Menü");
        paint(menu, 0, 0);
        menu.setOnClickListener(this::openMenu);
        header.addView(menu, new LinearLayout.LayoutParams(dp(48), dp(48)));
        root.addView(header);

        LinearLayout tabBar = new LinearLayout(this);
        FrameLayout content = new FrameLayout(this);
        String[] names = {"Uhr", "Mikros", "Cue"};
        View[] views = {new ClockView(this), createMics(), createCues()};
        for (int i = 0; i < names.length; i++) {
            int index = i;
            Button tab = button(names[i], 18);
            tab.setOnClickListener(view -> selectTab(index));
            tabs.add(tab);
            pages.add(views[i]);
            tabBar.addView(tab, spaced(new LinearLayout.LayoutParams(0, dp(48), 1)));
            content.addView(views[i], new FrameLayout.LayoutParams(-1, -1));
        }
        root.addView(tabBar);
        root.addView(content, new LinearLayout.LayoutParams(-1, 0, 1));

        message = label("", 14);
        message.setGravity(Gravity.CENTER);
        root.addView(message, new LinearLayout.LayoutParams(-1, -2));

        // Der Mikro-Knopf liegt unter den Seiten und ist deshalb immer sichtbar.
        Map<Integer, String> endings =
                Map.of(GREEN, " AN", RED, " STUMM", ORANGE, " an, Gruppe stumm", GRAY, "");
        Button pulpit = muteButton(Show.PULPIT.address(), Show.PREACHER.address(), 22,
                () -> desk.unmuteGroupFor(Show.PREACHER, Show.PULPIT),
                color -> "Pult-Mikro" + endings.get(color));
        root.addView(pulpit, spaced(new LinearLayout.LayoutParams(-1, dp(64))));
        return root;
    }

    private View createMics() {
        LinearLayout page = new LinearLayout(this);
        page.setOrientation(LinearLayout.VERTICAL);
        LinearLayout columns = new LinearLayout(this);
        columns.addView(createColumn(Show.PREACHER), new LinearLayout.LayoutParams(0, -1, 1));
        columns.addView(createColumn(Show.VOCALS), new LinearLayout.LayoutParams(0, -1, 1));
        page.addView(columns, new LinearLayout.LayoutParams(-1, 0, 1));
        page.addView(muteButton(Show.STREAM.address(), null, 18, color -> Show.STREAM.name()),
                spaced(new LinearLayout.LayoutParams(-1, dp(52))));
        return page;
    }

    private View createColumn(Show.Group group) {
        LinearLayout column = new LinearLayout(this);
        column.setOrientation(LinearLayout.VERTICAL);
        TextView name = label(group.name(), 18);
        name.setGravity(Gravity.CENTER);
        column.addView(name, new LinearLayout.LayoutParams(-1, dp(36)));

        LinearLayout row = new LinearLayout(this);
        row.addView(createFader(group), new LinearLayout.LayoutParams(dp(80), -1));
        LinearLayout buttons = new LinearLayout(this);
        buttons.setOrientation(LinearLayout.VERTICAL);
        LinearLayout.LayoutParams first = spaced(new LinearLayout.LayoutParams(-1, dp(56)));
        first.bottomMargin = dp(16);
        buttons.addView(muteButton(group.address(), null, 17, color -> "Gruppe"), first);
        for (Show.Channel channel : group.channels()) {
            buttons.addView(
                    muteButton(channel.address(), group.address(), 17, color -> channel.name()),
                    spaced(new LinearLayout.LayoutParams(-1, dp(56))));
        }
        ScrollView scroll = new ScrollView(this);
        scroll.addView(buttons);
        row.addView(scroll, new LinearLayout.LayoutParams(0, -1, 1));
        column.addView(row, new LinearLayout.LayoutParams(-1, 0, 1));
        return column;
    }

    private View createFader(Show.Group group) {
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        TextView text = label("?", 14);
        text.setGravity(Gravity.CENTER);

        // Beim Ziehen höchstens alle 50 ms senden, die letzte Stellung aber immer.
        long[] lastSent = {0};
        FaderView fader = new FaderView(this, (level, finished) -> {
            text.setText(levelToText(level));
            long now = SystemClock.elapsedRealtime();
            if (finished || now - lastSent[0] >= FADER_SEND_INTERVAL_MS) {
                lastSent[0] = now;
                desk.setFader(group.fader(), level);
            }
        });
        fader.setContentDescription("Fader " + group.name());
        refreshers.add(() -> {
            fader.setEnabled(desk.isReachable(group.fader()));
            Float level = desk.value(group.fader());
            if (level == null) {
                text.setText("?");
            } else if (!fader.isDragging()) {
                fader.setLevel(level);
                text.setText(levelToText(level));
            }
            fader.invalidate();
        });
        box.addView(fader, new LinearLayout.LayoutParams(-1, 0, 1));
        box.addView(text, new LinearLayout.LayoutParams(-1, dp(28)));
        return box;
    }

    /** Rechnet die Faderstellung mit der Kennlinie des X32 in dB um. */
    static String levelToText(float level) {
        if (level <= 0) return "-∞ dB";
        double db = level >= 0.5 ? 40 * level - 30
                : level >= 0.25 ? 80 * level - 50
                : level >= 0.0625 ? 160 * level - 70
                : 480 * level - 90;
        return String.format(Locale.ROOT, "%.1f dB", Math.round(db * 10) / 10.0 + 0.0);
    }

    private View createCues() {
        LinearLayout list = new LinearLayout(this);
        list.setOrientation(LinearLayout.VERTICAL);
        list.setGravity(Gravity.CENTER_HORIZONTAL);
        Map<Integer, Button> buttons = new HashMap<>();
        Show.CUES.forEach((cue, name) -> {
            Button button = button(name, 20);
            button.setOnClickListener(view -> {
                desk.goCue(cue);
                refresh();
            });
            buttons.put(cue, button);
            list.addView(button, spaced(new LinearLayout.LayoutParams(dp(280), dp(48))));
        });
        refreshers.add(() -> {
            Integer marked = markedCue();
            buttons.forEach((cue, button) -> {
                boolean isMarked = cue.equals(marked);
                button.setSelected(isMarked);
                paint(button, PLAIN, isMarked ? FRAME : 0);
            });
        });
        ScrollView scroll = new ScrollView(this);
        scroll.addView(list);
        return scroll;
    }

    /** Der am Pult markierte Cue. Das muss nicht der zuletzt geladene sein. */
    private Integer markedCue() {
        Float position = desk.value(Show.POSITION);
        return position != null && showsCues() ? Integer.valueOf(position.intValue()) : null;
    }

    private boolean showsCues() {
        Float control = desk.value(Show.CONTROL);
        return control == null || control == Show.CONTROL_CUES;
    }

    private interface Text {
        String forColor(int color);
    }

    /**
     * Grün heißt an, rot stumm, grau unbekannt. Orange: Der Kanal ist an, aber seine Gruppe ist
     * stumm. Ein Fragezeichen heißt: vom Pult nicht bestätigt.
     */
    private Button muteButton(String address, String group, int size, Text text) {
        return muteButton(address, group, size, null, text);
    }

    /** {@code whenGroupMuted} ersetzt das normale Umschalten, solange die Gruppe stumm ist. */
    private Button muteButton(
            String address, String group, int size, Runnable whenGroupMuted, Text text) {
        Button button = button("", size);
        Boolean[] shown = {null, false};
        Runnable refresher = () -> {
            // Während des Drückens nicht umschalten: Es gilt, was beim Drücken zu sehen war.
            if (button.isPressed()) return;
            shown[0] = desk.isOn(address);
            shown[1] = group != null && Boolean.FALSE.equals(desk.isOn(group));
            int color = shown[0] == null ? GRAY
                    : !shown[0] ? RED
                    : shown[1] ? ORANGE : GREEN;
            button.setText(text.forColor(color) + (desk.isConfirmed(address) ? "" : " ?"));
            button.setTag(color);
            paint(button, color, 0);
        };
        button.setOnClickListener(view -> {
            if (whenGroupMuted != null && shown[0] != null && shown[1]) {
                whenGroupMuted.run();
            } else {
                // Bei unbekanntem Zustand schaltet der erste Klick stumm.
                desk.setOn(address, Boolean.FALSE.equals(shown[0]));
            }
            // Der Knopf gilt hier noch als gedrückt.
            view.post(this::refresh);
        });
        refreshers.add(refresher);
        return button;
    }

    private void selectTab(int index) {
        for (int i = 0; i < pages.size(); i++) {
            pages.get(i).setVisibility(i == index ? View.VISIBLE : View.GONE);
            tabs.get(i).setSelected(i == index);
            paint(tabs.get(i), i == index ? ACCENT : PLAIN, 0);
        }
        refresh();
    }

    private void refresh() {
        refreshers.forEach(Runnable::run);
        boolean cues = pages.get(2).getVisibility() == View.VISIBLE;
        Integer marked = markedCue();
        String text;
        if (!desk.error().isEmpty()) {
            text = "Befehl nicht gesendet: " + desk.error();
        } else if (!desk.allReachable()) {
            text = NOT_CONFIRMED;
        } else if (cues && !showsCues()) {
            text = "Am Pult ist nicht die Cue-Liste ausgewählt";
        } else if (cues && !Show.CUES.containsKey(marked)) {
            text = "Am Pult ist ein anderer Cue markiert";
        } else {
            text = "";
        }
        message.setText(text);
    }

    private void updateTitle() {
        title.setText(isSimulation() ? "PultApp (SIMULATION)" : "PultApp");
    }

    private void openMenu(View anchor) {
        PopupMenu popup = new PopupMenu(this, anchor);
        popup.getMenu().add("Mischpult...").setOnMenuItemClickListener(item -> {
            editIp();
            return true;
        });
        String mode = isSimulation() ? "Mit dem Pult verbinden..." : "Zur Simulation wechseln";
        popup.getMenu().add(mode).setOnMenuItemClickListener(item -> {
            if (isSimulation()) askForMode(); else setSimulation(true);
            return true;
        });
        popup.getMenu().add("Bedienung").setOnMenuItemClickListener(item -> {
            showHelp("Bedienung", "bedienung.html");
            return true;
        });
        popup.getMenu().add("Keine Verbindung?").setOnMenuItemClickListener(item -> {
            showHelp("Keine Verbindung?", "verbindung.html");
            return true;
        });
        popup.getMenu().add("Nach Updates suchen").setOnMenuItemClickListener(item -> {
            quietCheck = false;
            updater.check();
            return true;
        });
        popup.getMenu().add("Über PultApp").setOnMenuItemClickListener(item -> {
            tell("PultApp Info", "Version: " + BuildConfig.VERSION_NAME
                    + "\nErstellt: " + BuildConfig.RELEASE_DATE
                    + "\n\nEntwickler: Matthias Machnik\n"
                    + "Entwickelt für: Versammlung bibelgläubiger Christen in Nieste n.e.V.");
            return true;
        });
        popup.show();
    }

    // Updates

    @Override public void checked(Updater.Release found, String error) {
        if (isFinishing()) return;
        if (found != null) {
            release = found;
            showUpdateButton();
            if (!quietCheck) offerUpdate();
        } else if (!quietCheck) {
            // Ohne Internet soll die App beim Start nicht mit Meldungen stören.
            tell("PultApp Update", error != null ? error
                    : "Version " + BuildConfig.VERSION_NAME + " ist aktuell.");
        }
    }

    private void showUpdateButton() {
        updateButton.setText("Update " + release.version());
        updateButton.setEnabled(true);
        updateButton.setVisibility(View.VISIBLE);
    }

    private void offerUpdate() {
        String notes = release.notes().isEmpty() ? "" : "\n\n" + release.notes();
        new AlertDialog.Builder(this)
                .setTitle("Version " + release.version() + " ist verfügbar")
                .setMessage("Installiert ist " + BuildConfig.VERSION_NAME + "." + notes
                        + "\n\nDie App schließt sich dafür. Das Mischpult läuft unverändert weiter.")
                .setPositiveButton("Installieren", (dialog, which) -> startUpdate())
                .setNegativeButton("Später", null)
                .show();
    }

    private void startUpdate() {
        if (!getPackageManager().canRequestPackageInstalls()) {
            new AlertDialog.Builder(this)
                    .setTitle("Einmalige Erlaubnis")
                    .setMessage("Erlaube der PultApp auf der nächsten Seite, Apps zu installieren. "
                            + "Tippe danach hier noch einmal auf den Update-Knopf.")
                    .setPositiveButton("Weiter", (dialog, which) -> startActivity(new Intent(
                            Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                            Uri.parse("package:" + getPackageName()))))
                    .setNegativeButton("Abbrechen", null)
                    .show();
            return;
        }
        updateButton.setEnabled(false);
        updater.install(release);
    }

    @Override public void progress(int percent) {
        updateButton.setText("Lädt: " + percent + " %");
    }

    @Override public void installFailed(String error) {
        if (isFinishing()) return;
        showUpdateButton();
        tell("PultApp Update", error);
    }

    // Kleine Helfer

    void showHelp(String heading, String file) {
        try (InputStream in = getAssets().open(file)) {
            String html = new String(in.readAllBytes(), StandardCharsets.UTF_8);
            tell(heading, Html.fromHtml(html, Html.FROM_HTML_MODE_LEGACY));
        } catch (IOException error) {
            throw new IllegalStateException("Hilfetext fehlt: " + file, error);
        }
    }

    private void tell(String heading, CharSequence text) {
        new AlertDialog.Builder(this)
                .setTitle(heading).setMessage(text).setPositiveButton("OK", null).show();
    }

    private int dp(float value) {
        return Math.round(value * getResources().getDisplayMetrics().density);
    }

    private TextView label(String text, int size) {
        TextView view = new TextView(this);
        view.setText(text);
        view.setTextSize(size);
        view.setTextColor(0xFFFFFFFF);
        view.setGravity(Gravity.CENTER_VERTICAL);
        return view;
    }

    private Button button(String text, int size) {
        Button button = new Button(this);
        button.setText(text);
        button.setTextSize(size);
        button.setTextColor(0xFFFFFFFF);
        button.setAllCaps(false);
        button.setMaxLines(1);
        // Lange Namen mit Fragezeichen werden kleiner statt abgeschnitten.
        button.setAutoSizeTextTypeUniformWithConfiguration(
                11, size, 1, TypedValue.COMPLEX_UNIT_SP);
        button.setMinWidth(0);
        button.setMinimumWidth(0);
        button.setPadding(dp(6), 0, dp(6), 0);
        button.setStateListAnimator(null);
        return button;
    }

    private void paint(Button button, int color, int frame) {
        String look = color + "/" + frame;
        // Nur bei einer Änderung neu zeichnen, refresh() läuft zehnmal pro Sekunde.
        if (look.equals(button.getTag(R.id.look))) return;
        button.setTag(R.id.look, look);
        GradientDrawable shape = new GradientDrawable();
        shape.setColor(color);
        shape.setCornerRadius(dp(6));
        if (frame != 0) shape.setStroke(dp(4), frame);
        button.setBackground(shape);
    }

    private LinearLayout.LayoutParams spaced(LinearLayout.LayoutParams params) {
        params.setMargins(dp(3), dp(3), dp(3), dp(3));
        return params;
    }
}
