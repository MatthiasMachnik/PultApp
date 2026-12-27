package de.matthiasmachnik.pultapp;

import android.app.PendingIntent;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.pm.PackageInstaller;
import android.os.Handler;
import android.os.Looper;
import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.function.IntConsumer;
import org.json.JSONException;
import org.json.JSONObject;

/** Sucht, lädt und installiert neue Fassungen. Das Mischpult ist daran nicht beteiligt. */
final class Updater {
    static final String URL =
            "https://github.com/MatthiasMachnik/PultApp/releases/latest/download/update.json";
    private static final String ACTION = "de.matthiasmachnik.pultapp.INSTALLED";
    private static final int MAX_INFO_BYTES = 100_000;

    record Release(String version, String notes, String url, String sha256, long size) {}

    interface Listener {
        /** {@code release} ist null, wenn die App aktuell ist. */
        void checked(Release release, String error);

        void progress(int percent);

        void installFailed(String error);
    }

    private final Context context;
    private final Listener listener;
    private final Handler main = new Handler(Looper.getMainLooper());
    private final ExecutorService worker = Executors.newSingleThreadExecutor();
    private final BroadcastReceiver receiver = new BroadcastReceiver() {
        @Override public void onReceive(Context ignored, Intent intent) {
            installerAnswered(intent);
        }
    };

    Updater(Context context, Listener listener) {
        this.context = context;
        this.listener = listener;
        IntentFilter filter = new IntentFilter(ACTION);
        context.registerReceiver(receiver, filter, Context.RECEIVER_NOT_EXPORTED);
    }

    void close() {
        context.unregisterReceiver(receiver);
        worker.shutdownNow();
    }

    void check() {
        worker.execute(() -> {
            try {
                Release release = findUpdate(URL, BuildConfig.VERSION_NAME);
                main.post(() -> listener.checked(release, null));
            } catch (IOException error) {
                main.post(() -> listener.checked(null, error.getMessage()));
            }
        });
    }

    void install(Release release) {
        worker.execute(() -> {
            File file = new File(context.getCacheDir(), "update.apk");
            try {
                download(release, file, percent -> main.post(() -> listener.progress(percent)));
                handToAndroid(file);
            } catch (IOException | RuntimeException error) {
                main.post(() -> listener.installFailed(String.valueOf(error.getMessage())));
            } finally {
                file.delete();
            }
        });
    }

    static Release findUpdate(String url, String current) throws IOException {
        ByteArrayOutputStream data = new ByteArrayOutputStream();
        try (InputStream in = open(url)) {
            byte[] chunk = new byte[8192];
            for (int n; (n = in.read(chunk)) > 0 && data.size() < MAX_INFO_BYTES; ) {
                data.write(chunk, 0, n);
            }
        }
        Release release = parse(new String(data.toByteArray(), StandardCharsets.UTF_8));
        return versionKey(release.version()) > versionKey(current) ? release : null;
    }

    static Release parse(String json) throws IOException {
        try {
            JSONObject info = new JSONObject(json);
            JSONObject file = info.getJSONObject("android");
            Release release = new Release(info.getString("version"), info.optString("notes"),
                    file.getString("url"), file.getString("sha256"), file.getLong("size"));
            versionKey(release.version());
            return release;
        } catch (JSONException | IllegalArgumentException error) {
            throw new IOException("Die Update-Information ist nicht lesbar.", error);
        }
    }

    static long versionKey(String version) {
        if (!version.matches("\\d{1,4}\\.\\d{1,4}\\.\\d{1,4}")) {
            throw new IllegalArgumentException("Ungültige Versionsnummer: " + version);
        }
        long key = 0;
        for (String part : version.split("\\.")) key = key * 10_000 + Long.parseLong(part);
        return key;
    }

    static void download(Release release, File target, IntConsumer progress) throws IOException {
        MessageDigest digest;
        try {
            digest = MessageDigest.getInstance("SHA-256");
        } catch (NoSuchAlgorithmException error) {
            throw new IOException(error);
        }
        long done = 0;
        int shown = -1;
        try (InputStream in = open(release.url());
                OutputStream out = Files.newOutputStream(target.toPath())) {
            byte[] chunk = new byte[64 * 1024];
            for (int n; (n = in.read(chunk)) > 0 && done <= release.size(); ) {
                out.write(chunk, 0, n);
                digest.update(chunk, 0, n);
                done += n;
                int percent = (int) Math.min(100, done * 100 / Math.max(1, release.size()));
                if (percent != shown) progress.accept(shown = percent);
            }
        }
        StringBuilder hash = new StringBuilder();
        for (byte b : digest.digest()) hash.append(String.format("%02x", b));
        if (done != release.size() || !hash.toString().equalsIgnoreCase(release.sha256())) {
            target.delete();
            throw new IOException("Die geladene Datei ist beschädigt. Es wurde nichts installiert.");
        }
    }

    private static InputStream open(String url) throws IOException {
        URL address = new URL(url);
        if (!address.getProtocol().equals("https") && !address.getHost().equals("127.0.0.1")) {
            throw new IOException("Die Update-Adresse ist nicht sicher (kein https).");
        }
        HttpURLConnection connection = (HttpURLConnection) address.openConnection();
        connection.setConnectTimeout(15_000);
        connection.setReadTimeout(15_000);
        int code;
        try {
            code = connection.getResponseCode();
        } catch (IOException error) {
            throw new IOException(
                    "Keine Verbindung zu GitHub. Bitte prüfe die Internetverbindung.", error);
        }
        if (code == 404) {
            throw new IOException("Zurzeit ist keine Fassung zum Herunterladen freigegeben.");
        }
        if (code != 200) {
            throw new IOException("GitHub antwortet gerade nicht richtig (Fehler " + code
                    + "). Bitte später versuchen.");
        }
        return connection.getInputStream();
    }

    /** Android prüft die Signatur selbst und fragt vor dem Installieren nach. */
    private void handToAndroid(File apk) throws IOException {
        PackageInstaller installer = context.getPackageManager().getPackageInstaller();
        PackageInstaller.SessionParams params =
                new PackageInstaller.SessionParams(PackageInstaller.SessionParams.MODE_FULL_INSTALL);
        params.setAppPackageName(context.getPackageName());
        int id = installer.createSession(params);
        try (PackageInstaller.Session session = installer.openSession(id)) {
            try (OutputStream out = session.openWrite("PultApp", 0, apk.length())) {
                Files.copy(apk.toPath(), out);
                session.fsync(out);
            }
            Intent intent = new Intent(ACTION).setPackage(context.getPackageName());
            int flags = PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_MUTABLE;
            session.commit(
                    PendingIntent.getBroadcast(context, id, intent, flags).getIntentSender());
        }
    }

    private void installerAnswered(Intent intent) {
        int status = intent.getIntExtra(
                PackageInstaller.EXTRA_STATUS, PackageInstaller.STATUS_FAILURE);
        if (status == PackageInstaller.STATUS_PENDING_USER_ACTION) {
            Intent question = intent.getParcelableExtra(Intent.EXTRA_INTENT, Intent.class);
            if (question != null) context.startActivity(question);
        } else if (status == PackageInstaller.STATUS_FAILURE_ABORTED) {
            listener.installFailed("Die Installation wurde abgebrochen.");
        } else if (status != PackageInstaller.STATUS_SUCCESS) {
            listener.installFailed("Android hat das Update abgelehnt: "
                    + intent.getStringExtra(PackageInstaller.EXTRA_STATUS_MESSAGE));
        }
    }
}
