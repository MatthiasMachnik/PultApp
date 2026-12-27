package de.matthiasmachnik.pultapp;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.Typeface;
import android.view.View;
import java.time.LocalTime;
import java.util.Locale;

/** Analoge Uhr mit dezenter Digitalanzeige, gezeichnet wie in {@code pultapp/clock.py}. */
final class ClockView extends View {
    private static final int FACE = 0xFF1E1E1E;
    private static final int RIM = 0xFF5F5F5F;
    private static final int HANDS = 0xFFF5F5F5;
    private static final int MINUTE_MARKS = 0xFF8C8C8C;
    private static final int DIGITAL = 0xFFA5A5A5;

    private final Paint line = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint fill = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint text = new Paint(Paint.ANTI_ALIAS_FLAG);

    ClockView(Context context) {
        super(context);
        line.setStyle(Paint.Style.STROKE);
        text.setTextAlign(Paint.Align.CENTER);
        text.setTypeface(Typeface.create(Typeface.DEFAULT, 600, false));
        setContentDescription("Uhr");
    }

    @Override protected void onDraw(Canvas canvas) {
        LocalTime now = LocalTime.now();
        // Ein Feld von 200 x 200 Einheiten um den Mittelpunkt
        float scale = Math.min(getWidth(), getHeight()) / 200f;
        canvas.scale(scale, scale);
        float right = getWidth() / scale;
        float bottom = getHeight() / scale;
        String digital =
                String.format(Locale.ROOT, "%02d:%02d", now.getHour(), now.getMinute());
        drawText(canvas, digital, right - 21, bottom - 9, 12, DIGITAL);

        canvas.translate(right / 2, bottom / 2);
        fill.setColor(FACE);
        canvas.drawCircle(0, 0, 97, fill);
        line.setStrokeCap(Paint.Cap.BUTT);
        line.setColor(RIM);
        line.setStrokeWidth(1.5f);
        canvas.drawCircle(0, 0, 97, line);
        for (int minute = 0; minute < 60; minute++) {
            boolean isHour = minute % 5 == 0;
            canvas.save();
            canvas.rotate(6 * minute);
            line.setColor(isHour ? HANDS : MINUTE_MARKS);
            line.setStrokeWidth(isHour ? 2.5f : 0.8f);
            canvas.drawLine(0, -92, 0, isHour ? -85 : -89, line);
            canvas.restore();
        }
        for (int hour = 1; hour <= 12; hour++) {
            double angle = Math.toRadians(30 * hour);
            float x = (float) (73 * Math.sin(angle));
            float y = (float) (-73 * Math.cos(angle));
            drawText(canvas, String.valueOf(hour), x, y, 17, HANDS);
        }

        float minutes = now.getMinute() + now.getSecond() / 60f;
        line.setStrokeCap(Paint.Cap.ROUND);
        drawHand(canvas, 30 * (now.getHour() % 12 + minutes / 60), 42, 7);
        drawHand(canvas, 6 * minutes, 61, 4.5f);
        fill.setColor(HANDS);
        canvas.drawCircle(0, 0, 5, fill);

        postInvalidateDelayed(1000 - now.getNano() / 1_000_000);
    }

    private void drawHand(Canvas canvas, float angle, float length, float width) {
        canvas.save();
        canvas.rotate(angle);
        line.setColor(HANDS);
        line.setStrokeWidth(width);
        canvas.drawLine(0, 0, 0, -length, line);
        canvas.restore();
    }

    private void drawText(Canvas canvas, String value, float x, float y, float size, int color) {
        text.setTextSize(size);
        text.setColor(color);
        canvas.drawText(value, x, y - (text.ascent() + text.descent()) / 2, text);
    }
}
