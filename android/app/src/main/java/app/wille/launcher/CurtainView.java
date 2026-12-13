package app.wille.launcher;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.text.TextPaint;
import android.view.MotionEvent;
import android.view.View;

/**
 * The cyan curtain with its stencil text and registration marks, as on the desktop. It covers the
 * screen from one edge, the screen underneath changes, and it uncovers from the other edge.
 */
final class CurtainView extends View {
    private final Paint mark = new Paint();
    private final TextPaint ink = new TextPaint(Paint.ANTI_ALIAS_FLAG);
    private float top, bottom;   // the part covered, as fractions of the height
    private int insetTop, insetBottom;

    CurtainView(Context context) {
        super(context);
        ink.setTypeface(Style.mono(context));
        ink.setColor(Style.STENCIL);
        mark.setColor(Style.STENCIL);
        mark.setAlpha(205);
    }

    void setInsets(int top, int bottom) {
        insetTop = top;
        insetBottom = bottom;
    }

    /** Covering: moving up, the top edge climbs from the bottom; moving down, the bottom edge falls from the top. */
    void cover(boolean up, float progress) {
        set(up ? 1f - progress : 0f, up ? 1f : progress);
    }

    /** Uncovering: moving up, the bottom edge climbs away; moving down, the top edge falls away. */
    void reveal(boolean up, float progress) {
        set(up ? 0f : progress, up ? 1f - progress : 1f);
    }

    private void set(float newTop, float newBottom) {
        top = newTop;
        bottom = newBottom;
        invalidate();
    }

    @Override public boolean onTouchEvent(MotionEvent event) {
        return true;   // nothing reaches the screens while the curtain is moving
    }

    @Override protected void onDraw(Canvas canvas) {
        int w = getWidth();
        int h = getHeight();
        int y0 = Math.round(h * top);
        int y1 = Math.round(h * bottom);
        if (y1 <= y0) return;
        canvas.save();
        canvas.clipRect(0, y0, w, y1);
        canvas.drawColor(Style.CYAN);

        ink.setTextSize(Style.sp(getContext(), 11));
        ink.setLetterSpacing(0.18f);
        ink.setTextAlign(Paint.Align.RIGHT);
        float right = w - Style.dp(getContext(), 16);
        float y = insetTop + Style.dp(getContext(), 30);
        canvas.drawText("BACKUP", right, y, ink);
        canvas.drawText("NERV-C3", right, y + Style.dp(getContext(), 17), ink);

        ink.setTextSize(Style.sp(getContext(), 24));
        ink.setLetterSpacing(0.2f);
        ink.setTextAlign(Paint.Align.CENTER);
        canvas.drawText("SYSTEM-03", w / 2f, h / 2f - (ink.ascent() + ink.descent()) / 2f, ink);

        int arm = Style.dp(getContext(), 12);
        int stroke = Math.max(1, Style.dp(getContext(), 2));
        int gap = Style.dp(getContext(), 8);
        int[] xs = {gap, w - gap - arm};
        int[] ys = {insetTop + gap, h - insetBottom - gap - arm};
        for (int xi = 0; xi < 2; xi++) {
            for (int yi = 0; yi < 2; yi++) {
                int x = xs[xi];
                int yy = ys[yi];
                canvas.drawRect(x, yi == 1 ? yy + arm - stroke : yy, x + arm, yi == 1 ? yy + arm : yy + stroke, mark);
                canvas.drawRect(xi == 1 ? x + arm - stroke : x, yy, xi == 1 ? x + arm : x + stroke, yy + arm, mark);
            }
        }
        canvas.restore();
    }
}
