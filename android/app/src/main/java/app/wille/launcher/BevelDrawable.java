package app.wille.launcher;

import android.graphics.Canvas;
import android.graphics.ColorFilter;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.PixelFormat;
import android.graphics.Rect;
import android.graphics.drawable.Drawable;

/** A black panel with a thin cyan outline and two cut corners (top left, bottom right): angles, not curves. */
final class BevelDrawable extends Drawable {
    private final Paint fill = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint outline = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Path path = new Path();
    private final float cut;

    BevelDrawable(float cutPx, float strokePx) {
        cut = cutPx;
        fill.setColor(Style.PAPER);
        outline.setColor(Style.CYAN);
        outline.setStyle(Paint.Style.STROKE);
        outline.setStrokeWidth(strokePx);
        outline.setStrokeJoin(Paint.Join.MITER);
    }

    @Override protected void onBoundsChange(Rect bounds) {
        float half = outline.getStrokeWidth() / 2f;
        float l = bounds.left + half, t = bounds.top + half, r = bounds.right - half, b = bounds.bottom - half;
        path.reset();
        path.moveTo(l + cut, t);
        path.lineTo(r, t);
        path.lineTo(r, b - cut);
        path.lineTo(r - cut, b);
        path.lineTo(l, b);
        path.lineTo(l, t + cut);
        path.close();
    }

    @Override public void draw(Canvas canvas) {
        canvas.drawPath(path, fill);
        canvas.drawPath(path, outline);
    }

    @Override public void setAlpha(int alpha) {
        fill.setAlpha(alpha);
        outline.setAlpha(alpha);
    }

    @Override public void setColorFilter(ColorFilter filter) {
        fill.setColorFilter(filter);
        outline.setColorFilter(filter);
    }

    @Override public int getOpacity() {
        return PixelFormat.TRANSLUCENT;
    }
}
