package app.wille.launcher;

import android.animation.Animator;
import android.animation.AnimatorListenerAdapter;
import android.animation.ValueAnimator;
import android.content.Context;
import android.graphics.Rect;
import android.text.TextUtils;
import android.view.Gravity;
import android.view.View;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.TextView;

import java.util.List;

import app.wille.launcher.logic.Dtg;

/**
 * The menu that opens on a long press and in the settings: a bevelled card at the bottom with a
 * title and numbered rows. It is wiped into view from its bottom edge, like a curtain. A tap beside
 * the card closes it.
 */
final class SheetView extends FrameLayout {
    static final class Item {
        final String label;
        final String value;
        final Runnable action;
        final boolean keepOpen;

        Item(String label, String value, Runnable action, boolean keepOpen) {
            this.label = label;
            this.value = value;
            this.action = action;
            this.keepOpen = keepOpen;
        }
    }

    private final LinearLayout card;
    private final TextView title;
    private int bottomInset;
    private boolean showing;
    private boolean reduced;
    private ValueAnimator animator;

    SheetView(Context context) {
        super(context);
        setVisibility(GONE);
        setOnClickListener(new OnClickListener() {
            @Override public void onClick(View v) {
                dismiss();
            }
        });

        card = new LinearLayout(context);
        card.setOrientation(LinearLayout.VERTICAL);
        card.setBackground(new BevelDrawable(Style.dp(context, 10), Math.max(1, Style.dp(context, 1))));
        card.setClickable(true);   // a tap on the card must not reach the closing area behind it
        card.setPadding(0, 0, 0, Style.dp(context, 6));
        addView(card, new LayoutParams(LayoutParams.MATCH_PARENT, LayoutParams.WRAP_CONTENT, Gravity.BOTTOM | Gravity.CENTER_HORIZONTAL));

        title = new TextView(context);
        title.setTypeface(Style.mono(context));
        title.setTextSize(android.util.TypedValue.COMPLEX_UNIT_SP, 12);
        title.setLetterSpacing(0.2f);
        title.setTextColor(Style.MUTED);
        title.setSingleLine(true);
        title.setEllipsize(TextUtils.TruncateAt.END);
        title.setPadding(Style.dp(context, 20), Style.dp(context, 18), Style.dp(context, 20), Style.dp(context, 10));
    }

    void setInsets(int bottom) {
        bottomInset = bottom;
        requestLayout();
    }

    void setReduced(boolean reduced) {
        this.reduced = reduced;
    }

    boolean isShowing() {
        return showing;
    }

    @Override protected void onMeasure(int widthSpec, int heightSpec) {
        int w = MeasureSpec.getSize(widthSpec);
        LayoutParams lp = (LayoutParams) card.getLayoutParams();
        lp.width = Math.min(w - 2 * Style.dp(getContext(), 16), Style.dp(getContext(), 440));
        lp.bottomMargin = Style.dp(getContext(), 16) + bottomInset;
        super.onMeasure(widthSpec, heightSpec);
    }

    /** Fills the card and shows it; animate is false when the rows of an open card are only replaced. */
    void show(String heading, List<Item> items, boolean animate) {
        card.removeAllViews();
        title.setText(heading);
        card.addView(title);
        int n = 1;
        for (final Item item : items) {
            RowView row = new RowView(getContext());
            row.bind(Dtg.pad(n++) + "//", item.label, item.value, null, true);
            row.setOnClickListener(new OnClickListener() {
                @Override public void onClick(View v) {
                    if (!item.keepOpen) dismissNow();
                    item.action.run();
                }
            });
            card.addView(row, new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, Style.dp(getContext(), RowView.HEIGHT_DP)));
        }
        boolean opening = !showing;
        showing = true;
        setVisibility(VISIBLE);
        if (opening && animate && !reduced) {
            card.setClipBounds(new Rect(0, 100000, 1, 100000));   // hidden until it has a size
            card.addOnLayoutChangeListener(new OnLayoutChangeListener() {
                @Override public void onLayoutChange(View v, int l, int t, int r, int b, int oldL, int oldT, int oldR, int oldB) {
                    card.removeOnLayoutChangeListener(this);
                    wipe(true);
                }
            });
        } else {
            card.setClipBounds(null);
        }
    }

    void dismiss() {
        if (!showing) return;
        if (reduced) {
            dismissNow();
        } else {
            showing = false;
            wipe(false);
        }
    }

    void dismissNow() {
        if (animator != null) animator.cancel();
        showing = false;
        card.setClipBounds(null);
        setVisibility(GONE);
    }

    private void wipe(final boolean opening) {
        if (animator != null) animator.cancel();
        final int w = card.getWidth();
        final int h = card.getHeight();
        animator = ValueAnimator.ofFloat(0f, 1f);
        animator.setDuration(opening ? Style.REVEAL_MS : Style.COVER_MS);
        animator.setInterpolator(opening ? Style.REVEAL : Style.COVER);
        animator.addUpdateListener(new ValueAnimator.AnimatorUpdateListener() {
            @Override public void onAnimationUpdate(ValueAnimator a) {
                float p = (Float) a.getAnimatedValue();
                int top = Math.round(h * (opening ? 1f - p : p));
                card.setClipBounds(new Rect(0, top, w, h));
            }
        });
        animator.addListener(new AnimatorListenerAdapter() {
            private boolean cancelled;

            @Override public void onAnimationCancel(Animator a) {
                cancelled = true;
            }

            @Override public void onAnimationEnd(Animator a) {
                if (cancelled) return;
                card.setClipBounds(null);
                if (!opening) setVisibility(GONE);
            }
        });
        animator.start();
    }
}
