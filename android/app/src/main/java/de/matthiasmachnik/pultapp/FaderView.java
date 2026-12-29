package de.matthiasmachnik.pultapp;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.LinearGradient;
import android.graphics.Matrix;
import android.graphics.Paint;
import android.graphics.Shader;
import android.view.MotionEvent;
import android.view.View;
import android.view.ViewConfiguration;

/**
 * Fader im Stil des X32. Die weiße Linie der Kappe liegt genau auf der Stellung.
 *
 * <p>Die Kappe springt nie zum Finger, sondern folgt nur dessen Bewegung. Ein einfaches Antippen
 * verstellt deshalb nichts. Doppeltes Antippen stellt den Fader auf 0 dB.
 */
final class FaderView extends View {
    interface Listener {
        void moved(float level, boolean finished);
    }

    static final float ZERO_DB = 0.75f;
    private static final float CAP_WIDTH = 42;
    private static final float CAP_HEIGHT = 72;
    private static final float SCALE_WIDTH = 22;
    private static final int[] SCALE = {10, 5, 0, -5, -10, -20, -30, -40, -50, -60};

    private final Listener listener;
    private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint capPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Matrix capMatrix = new Matrix();
    private final Shader capShader;
    private final float dp = getResources().getDisplayMetrics().density;
    private float level;
    private float startY;
    private float startLevel;
    private boolean touched;
    private boolean dragging;
    private long lastTap = -1;

    FaderView(Context context, Listener listener) {
        super(context);
        this.listener = listener;
        // Die Kappe ist zur Mitte hin eingewölbt.
        capShader = new LinearGradient(0, -CAP_HEIGHT / 2 * dp, 0, CAP_HEIGHT / 2 * dp,
                new int[] {0xFF6E6E6E, 0xFF4A4A4A, 0xFF1C1C1C, 0xFF3C3C3C, 0xFF2A2A2A},
                new float[] {0, 0.12f, 0.48f, 0.88f, 1}, Shader.TileMode.CLAMP);
        capPaint.setShader(capShader);
        paint.setTextSize(11 * dp);
        paint.setTextAlign(Paint.Align.RIGHT);
        setEnabled(false);
    }

    void setLevel(float level) {
        this.level = level;
        invalidate();
    }

    /** Ob gerade ein Finger auf dem Fader liegt. */
    boolean isDragging() {
        return touched;
    }

    /** Lässt den Fader los. Der Finger bewegt ihn erst nach erneutem Antippen wieder. */
    void release() {
        touched = false;
        lastTap = -1;
    }

    static float dbToLevel(float db) {
        return db >= -10 ? (db + 30) / 40 : db >= -30 ? (db + 50) / 80 : (db + 70) / 160;
    }

    private float travel() {
        return Math.max(1, getHeight() - CAP_HEIGHT * dp);
    }

    /** Höhe der Mittellinie für eine Stellung zwischen 0 und 1. */
    float positionY(float value) {
        return CAP_HEIGHT / 2 * dp + (1 - value) * travel();
    }

    @Override protected void onDraw(Canvas canvas) {
        float center = (SCALE_WIDTH * dp + getWidth()) / 2;
        for (int db : SCALE) drawMark(canvas, center, String.valueOf(Math.abs(db)), dbToLevel(db));
        drawMark(canvas, center, "∞", 0);
        paint.setColor(0xFF0C0C0C);
        canvas.drawRoundRect(center - 3 * dp, positionY(1) - 4 * dp, center + 3 * dp,
                positionY(0) + 4 * dp, 3 * dp, 3 * dp, paint);
        drawCap(canvas, center, positionY(level));
    }

    private void drawMark(Canvas canvas, float center, String text, float value) {
        boolean isZero = value == ZERO_DB;
        float y = positionY(value);
        float half = (isZero ? 1 : 0.5f) * dp;
        paint.setColor(isZero ? 0xFFF5F5F5 : 0xFF8C8C8C);
        canvas.drawRect(center - 26 * dp, y - half, center - 8 * dp, y + half, paint);
        canvas.drawRect(center + 8 * dp, y - half, center + 26 * dp, y + half, paint);
        canvas.drawText(text, (SCALE_WIDTH - 5) * dp,
                y - (paint.ascent() + paint.descent()) / 2, paint);
    }

    private void drawCap(Canvas canvas, float center, float y) {
        float left = center - CAP_WIDTH / 2 * dp;
        float right = center + CAP_WIDTH / 2 * dp;
        float half = (CAP_HEIGHT / 2 - 1) * dp;
        paint.setColor(0xFF050505);
        canvas.drawRoundRect(left - dp, y - half - dp, right + dp, y + half + dp,
                5 * dp, 5 * dp, paint);
        capMatrix.setTranslate(0, y);
        capShader.setLocalMatrix(capMatrix);
        canvas.drawRoundRect(left, y - half, right, y + half, 4 * dp, 4 * dp, capPaint);
        for (int offset = -24; offset <= 24; offset += 6) {
            if (Math.abs(offset) < 10) continue;
            float groove = y + offset * dp;
            paint.setColor(0xFF0E0E0E);
            canvas.drawRect(left + 4 * dp, groove - dp, right - 4 * dp, groove + dp / 2, paint);
            paint.setColor(0xFF707070);
            canvas.drawRect(left + 4 * dp, groove + dp / 2, right - 4 * dp, groove + dp, paint);
        }
        paint.setColor(isEnabled() ? 0xFFFFFFFF : 0xFF8C8C8C);
        canvas.drawRect(left, y - 1.5f * dp, right, y + 1.5f * dp, paint);
    }

    @Override public boolean onTouchEvent(MotionEvent event) {
        switch (event.getActionMasked()) {
            case MotionEvent.ACTION_DOWN -> {
                if (!isEnabled()) return false;
                touched = true;
                dragging = false;
                startY = event.getY();
                startLevel = level;
            }
            case MotionEvent.ACTION_MOVE -> {
                // Reißt die Verbindung ab, bleibt der Fader stehen.
                if (!isEnabled()) touched = false;
                if (!touched) return true;
                if (!dragging) {
                    // Ein leichtes Zittern beim Antippen zählt nicht als Ziehen.
                    int slop = ViewConfiguration.get(getContext()).getScaledTouchSlop();
                    if (Math.abs(startY - event.getY()) < slop) return true;
                    dragging = true;
                    // Ab jetzt verschiebt der Finger nur den Fader und nicht die ganze Reihe.
                    getParent().requestDisallowInterceptTouchEvent(true);
                    startY = event.getY();
                }
                float next = startLevel + (startY - event.getY()) / travel();
                next = Math.max(0, Math.min(1, next));
                if (next != level) {
                    setLevel(next);
                    listener.moved(next, false);
                }
            }
            case MotionEvent.ACTION_UP -> {
                if (touched && isEnabled()) finishTouch(event.getEventTime());
                touched = false;
            }
            case MotionEvent.ACTION_CANCEL -> {
                if (touched && level != startLevel) listener.moved(level, true);
                touched = false;
                lastTap = -1;
            }
            default -> { }
        }
        return true;
    }

    private void finishTouch(long time) {
        if (dragging) {
            lastTap = -1;
            if (level != startLevel) listener.moved(level, true);
        } else if (lastTap >= 0 && time - lastTap <= 2L * ViewConfiguration.getDoubleTapTimeout()) {
            lastTap = -1;
            setLevel(ZERO_DB);
            listener.moved(ZERO_DB, true);
        } else {
            lastTap = time;
        }
    }
}
