package app.wille.launcher;

import android.content.Context;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.ColorMatrix;
import android.graphics.ColorMatrixColorFilter;
import android.graphics.Paint;
import android.os.SystemClock;
import android.text.TextPaint;
import android.text.TextUtils;
import android.view.View;

/**
 * One row of a list, drawn like the rows of the desktop menus: a number, an optional icon, a label,
 * an optional value on the right. A press fills the row with cyan from the left.
 */
final class RowView extends View {
    static final int HEIGHT_DP = 54;

    private static final ColorMatrixColorFilter GREY = greyFilter();

    private final TextPaint text = new TextPaint(Paint.ANTI_ALIAS_FLAG);
    private final Paint fillPaint = new Paint();
    private final Paint iconPaint = new Paint(Paint.FILTER_BITMAP_FLAG);
    private final int side, bar, numberWidth, line;
    private final float big, small;

    private String number = "";
    private String label = "";
    private String value = "";
    private Bitmap icon;
    private boolean greyIcon = true;
    private CharSequence shown = "";
    private boolean dirty = true;
    private float fill, target;
    private long lastTick;

    RowView(Context context) {
        super(context);
        text.setTypeface(Style.mono(context));
        side = Style.dp(context, 20);
        bar = Style.dp(context, 6);
        line = Style.dp(context, 3);
        numberWidth = Style.dp(context, 46);
        big = Style.sp(context, 15);
        small = Style.sp(context, 11);
        text.setLetterSpacing(0.06f);
    }

    private static ColorMatrixColorFilter greyFilter() {
        ColorMatrix matrix = new ColorMatrix();
        matrix.setSaturation(0f);
        return new ColorMatrixColorFilter(matrix);
    }

    void bind(String number, String label, String value, Bitmap icon, boolean greyIcon) {
        this.number = number;
        this.label = label;
        this.value = value;
        this.icon = icon;
        this.greyIcon = greyIcon;
        dirty = true;
        fill = 0f;
        target = 0f;
        lastTick = 0;
        setContentDescription(value.isEmpty() ? label : label + ", " + value);
        invalidate();
    }

    @Override public void setPressed(boolean pressed) {
        super.setPressed(pressed);
        target = pressed ? 1f : 0f;
        lastTick = 0;
        invalidate();
    }

    @Override protected void onMeasure(int widthSpec, int heightSpec) {
        setMeasuredDimension(resolveSize(Style.dp(getContext(), 200), widthSpec), Style.dp(getContext(), HEIGHT_DP));
    }

    @Override protected void onSizeChanged(int w, int h, int oldw, int oldh) {
        dirty = true;
    }

    private float baseline(int height) {
        return height / 2f - (text.ascent() + text.descent()) / 2f;
    }

    @Override protected void onDraw(Canvas canvas) {
        long now = SystemClock.uptimeMillis();
        if (fill != target) {
            float step = lastTick == 0 ? 0f : (now - lastTick) / (float) Style.ROW_MS;
            lastTick = now;
            fill = target > fill ? Math.min(target, fill + step) : Math.max(target, fill - step);
        } else {
            lastTick = 0;
        }
        int w = getWidth();
        int h = getHeight();
        if (fill > 0f) {
            fillPaint.setColor(Style.CYAN);
            canvas.drawRect(bar, line, bar + (w - 2 * bar) * fill, h - line, fillPaint);
        }
        boolean dark = fill > 0.5f;
        int ink = dark ? Style.DARK_INK : Style.INK;
        int muted = dark ? Style.DARK_INK : Style.MUTED;
        float x = side;

        text.setTextAlign(Paint.Align.LEFT);
        if (!number.isEmpty()) {
            text.setTextSize(small);
            text.setColor(muted);
            canvas.drawText(number, x, baseline(h), text);
            x += numberWidth;
        }
        if (icon != null) {
            iconPaint.setColorFilter(greyIcon ? GREY : null);
            canvas.drawBitmap(icon, x, (h - icon.getHeight()) / 2f, iconPaint);
            x += icon.getWidth() + Style.dp(getContext(), 14);
        }
        float valueWidth = 0f;
        if (!value.isEmpty()) {
            text.setTextSize(small);
            text.setColor(dark ? Style.DARK_INK : Style.CYAN);
            text.setTextAlign(Paint.Align.RIGHT);
            canvas.drawText(value, w - side, baseline(h), text);
            valueWidth = text.measureText(value) + Style.dp(getContext(), 12);
            text.setTextAlign(Paint.Align.LEFT);
        }
        text.setTextSize(big);
        text.setColor(ink);
        if (dirty) {
            shown = TextUtils.ellipsize(label, text, Math.max(0f, w - x - side - valueWidth), TextUtils.TruncateAt.END);
            dirty = false;
        }
        canvas.drawText(shown, 0, shown.length(), x, baseline(h), text);

        fillPaint.setColor(Style.LINE);
        canvas.drawRect(Style.dp(getContext(), 12), h - 1, w - Style.dp(getContext(), 12), h, fillPaint);
        if (fill != target) postInvalidateOnAnimation();
    }
}
