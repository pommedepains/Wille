package app.wille.launcher;

import android.content.Context;
import android.graphics.Typeface;
import android.util.TypedValue;
import android.view.animation.Interpolator;
import android.view.animation.PathInterpolator;

import app.wille.launcher.logic.Precedence;

/** Colours, durations and sizes: the same as the desktop (black, white, cyan, orange only for an alert). */
final class Style {
    private Style() {}

    static final int PAPER = 0xFF000000;
    static final int INK = 0xFFE8E8E8;
    static final int MUTED = 0xFF969CA2;
    static final int LINE = 0xFF262627;
    static final int CYAN = 0xFF1EC8F0;
    static final int ORANGE = 0xFFFF8A1F;
    static final int DARK_INK = 0xFF0A0A0A;   // text on a cyan or orange fill
    static final int STENCIL = 0xFF080D14;    // text on the curtain

    // The desktop curtain closes in 420 ms and opens in 340 ms; on a phone the cover is shorter.
    static final int COVER_MS = 260;
    static final int REVEAL_MS = 340;
    static final int ROW_MS = 220;
    static final Interpolator COVER = new PathInterpolator(0.76f, 0f, 0.24f, 1f);
    static final Interpolator REVEAL = new PathInterpolator(0.16f, 1f, 0.3f, 1f);

    private static Typeface mono;

    /** fonts/mono.ttf from the assets if there is one (JetBrains Mono, say), the system monospace otherwise. */
    static Typeface mono(Context context) {
        if (mono == null) {
            try {
                mono = Typeface.createFromAsset(context.getAssets(), "fonts/mono.ttf");
            } catch (RuntimeException missing) {
                mono = Typeface.MONOSPACE;
            }
        }
        return mono;
    }

    static int dp(Context context, float value) {
        return Math.round(value * context.getResources().getDisplayMetrics().density);
    }

    static float sp(Context context, float value) {
        return TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_SP, value, context.getResources().getDisplayMetrics());
    }

    static int accent(Precedence precedence) {
        switch (precedence) {
            case FLASH: return ORANGE;
            case PRIORITY: return CYAN;
            default: return MUTED;
        }
    }
}
