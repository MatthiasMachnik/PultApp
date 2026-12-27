package de.matthiasmachnik.pultapp;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.view.MotionEvent;
import android.view.View;

/**
 * Senkrechter Fader.
 *
 * <p>Der Regler springt nie zum Finger, sondern folgt nur dessen Bewegung. So kann ein
 * versehentliches Antippen die Lautstärke nicht verstellen.
 */
final class FaderView extends View {
    interface Listener {
        void moved(float level, boolean finished);
    }

    private final Listener listener;
    private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final float dp = getResources().getDisplayMetrics().density;
    private float level;
    private float startY;
    private float startLevel;
    private boolean dragging;

    FaderView(Context context, Listener listener) {
        super(context);
        this.listener = listener;
        setEnabled(false);
    }

    void setLevel(float level) {
        this.level = level;
        invalidate();
    }

    boolean isDragging() {
        return dragging;
    }

    private float knobHeight() {
        return 40 * dp;
    }

    private float travel() {
        return Math.max(1, getHeight() - knobHeight());
    }

    @Override protected void onDraw(Canvas canvas) {
        float center = getWidth() / 2f;
        float half = knobHeight() / 2;
        float y = half + (1 - level) * travel();
        paint.setColor(0xFF191919);
        canvas.drawRoundRect(center - 3 * dp, half, center + 3 * dp, getHeight() - half,
                3 * dp, 3 * dp, paint);
        // Strich bei 0 dB
        paint.setColor(0xFF8C8C8C);
        float zero = half + 0.25f * travel();
        canvas.drawRect(center - 20 * dp, zero - dp / 2, center + 20 * dp, zero + dp / 2, paint);
        paint.setColor(isEnabled() ? 0xFFF5F5F5 : 0xFF6A6A6A);
        canvas.drawRoundRect(center - 16 * dp, y - half + 2 * dp, center + 16 * dp,
                y + half - 2 * dp, 5 * dp, 5 * dp, paint);
        paint.setColor(0xFF353535);
        canvas.drawRect(center - 16 * dp, y - dp, center + 16 * dp, y + dp, paint);
    }

    @Override public boolean onTouchEvent(MotionEvent event) {
        switch (event.getActionMasked()) {
            case MotionEvent.ACTION_DOWN -> {
                if (!isEnabled()) return false;
                dragging = true;
                startY = event.getY();
                startLevel = level;
            }
            case MotionEvent.ACTION_MOVE -> {
                // Reißt die Verbindung ab, bleibt der Fader stehen.
                if (!isEnabled()) dragging = false;
                if (!dragging) return true;
                float next = startLevel + (startY - event.getY()) / travel();
                next = Math.max(0, Math.min(1, next));
                if (next != level) {
                    setLevel(next);
                    listener.moved(next, false);
                }
            }
            case MotionEvent.ACTION_UP, MotionEvent.ACTION_CANCEL -> {
                if (dragging && level != startLevel) listener.moved(level, true);
                dragging = false;
            }
            default -> { }
        }
        return true;
    }
}
