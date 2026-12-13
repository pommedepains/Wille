package app.wille.launcher;

import android.content.Context;
import android.graphics.Bitmap;
import android.os.Handler;
import android.os.Looper;
import android.text.SpannableString;
import android.text.Spanned;
import android.text.style.ForegroundColorSpan;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.MotionEvent;
import android.view.View;
import android.view.ViewConfiguration;
import android.view.ViewGroup;
import android.widget.TextView;

import java.util.ArrayList;
import java.util.List;

import app.wille.launcher.logic.Dtg;
import app.wille.launcher.logic.Entry;
import app.wille.launcher.logic.Precedence;

/**
 * The home screen: the clock and the military date-time group, the battery read as a precedence,
 * the pinned applications as numbered rows, and a foot to open the list of applications. A swipe
 * up anywhere opens it too; a long press on an empty place opens the settings.
 */
final class HomeView extends ViewGroup {
    interface Listener {
        void onOpenDrawer();
        void onOpen(Entry entry);
        void onOptions(Entry entry);
        void onSettings();
    }

    private static final int MAX_WIDTH_DP = 560;

    private final TextView brand, status, clock, dtg, date, foot, empty;
    private final List<RowView> rows = new ArrayList<>();
    private final Handler handler = new Handler(Looper.getMainLooper());
    private final int slop;
    private final int rowHeight;
    private Listener listener;
    private int padL, padT, padR, padB;
    private int fit, statusHeight, blockHeight;
    private float downX, downY;
    private boolean swiping, longPressed;

    private final Runnable longPress = new Runnable() {
        @Override public void run() {
            longPressed = true;
            if (listener != null) listener.onSettings();
        }
    };

    HomeView(Context context) {
        super(context);
        slop = ViewConfiguration.get(context).getScaledTouchSlop();
        rowHeight = Style.dp(context, RowView.HEIGHT_DP);
        brand = text(12, Style.MUTED, 0.3f);
        brand.setText("WILLE");
        status = text(12, Style.MUTED, 0.12f);
        status.setGravity(Gravity.END);
        clock = text(76, Style.INK, 0.02f);
        dtg = text(17, Style.CYAN, 0.2f);
        date = text(12, Style.MUTED, 0.14f);
        foot = text(11, Style.MUTED, 0.2f);
        foot.setGravity(Gravity.CENTER);
        foot.setMinHeight(Style.dp(context, 64));
        foot.setText("SWIPE UP // ALL APPLICATIONS");
        foot.setOnClickListener(new OnClickListener() {
            @Override public void onClick(View v) {
                if (listener != null) listener.onOpenDrawer();
            }
        });
        empty = text(11, Style.MUTED, 0.14f);
        empty.setText("NOTHING PINNED // HOLD AN APPLICATION IN THE LIST");
        empty.setPadding(0, Style.dp(context, 12), 0, Style.dp(context, 12));
        for (View v : new View[] {brand, status, clock, dtg, date, empty, foot}) addView(v);
        clock.setTextAlignment(TEXT_ALIGNMENT_VIEW_START);
    }

    private TextView text(int sp, int color, float spacing) {
        TextView t = new TextView(getContext());
        t.setTypeface(Style.mono(getContext()));
        t.setTextSize(TypedValue.COMPLEX_UNIT_SP, sp);
        t.setTextColor(color);
        t.setLetterSpacing(spacing);
        t.setSingleLine(true);
        t.setIncludeFontPadding(false);
        return t;
    }

    void setListener(Listener listener) {
        this.listener = listener;
    }

    void setInsets(int l, int t, int r, int b) {
        padL = l;
        padT = t;
        padR = r;
        padB = b;
        requestLayout();
    }

    void setTime(String hhmm, String group, String dateLine) {
        SpannableString shownClock = new SpannableString(hhmm);
        int colon = hhmm.indexOf(':');
        if (colon >= 0) shownClock.setSpan(new ForegroundColorSpan(Style.CYAN), colon, colon + 1, Spanned.SPAN_EXCLUSIVE_EXCLUSIVE);
        clock.setText(shownClock);
        dtg.setText(group);
        date.setText(dateLine);
    }

    void setBattery(int percent, boolean charging, Precedence precedence) {
        String level = percent < 0 ? "--" : percent + "%";
        status.setText((charging ? "CHG " : "BAT ") + level + " // " + precedence.name());
        status.setTextColor(Style.accent(precedence));
    }

    void setCount(int count) {
        foot.setText("SWIPE UP // ALL APPLICATIONS [" + Dtg.pad(count) + "]");
    }

    /** The pinned applications, in order; the rows that do not fit the screen are kept but not shown. */
    void setPinned(List<Entry> pinned, Icons icons, String iconMode) {
        for (RowView row : rows) removeView(row);
        rows.clear();
        boolean showIcons = !iconMode.equals("off");
        boolean grey = iconMode.equals("grey");
        int n = 1;
        for (final Entry entry : pinned) {
            RowView row = new RowView(getContext());
            Bitmap icon = showIcons ? icons.get(entry) : null;
            row.bind(Dtg.pad(n++) + "//", entry.label, "", icon, grey);
            row.setOnClickListener(new OnClickListener() {
                @Override public void onClick(View v) {
                    if (listener != null) listener.onOpen(entry);
                }
            });
            row.setOnLongClickListener(new OnLongClickListener() {
                @Override public boolean onLongClick(View v) {
                    if (listener != null) listener.onOptions(entry);
                    return true;
                }
            });
            rows.add(row);
            addView(row);
        }
        empty.setVisibility(pinned.isEmpty() ? VISIBLE : GONE);
        requestLayout();
    }

    // ── Layout: the clock block sits in the free space, the rows rest on the foot ──

    private int innerWidth(int width) {
        return Math.min(width - padL - padR, Style.dp(getContext(), MAX_WIDTH_DP));
    }

    @Override protected void onMeasure(int widthSpec, int heightSpec) {
        int w = MeasureSpec.getSize(widthSpec);
        int h = MeasureSpec.getSize(heightSpec);
        setMeasuredDimension(w, h);
        int inner = innerWidth(w);
        int exact = MeasureSpec.makeMeasureSpec(inner, MeasureSpec.EXACTLY);
        int limit = MeasureSpec.makeMeasureSpec(inner / 2, MeasureSpec.AT_MOST);
        int any = MeasureSpec.makeMeasureSpec(0, MeasureSpec.UNSPECIFIED);
        brand.measure(limit, any);
        status.measure(limit, any);
        clock.measure(exact, any);
        dtg.measure(exact, any);
        date.measure(exact, any);
        empty.measure(exact, any);
        foot.measure(exact, any);
        statusHeight = Math.max(brand.getMeasuredHeight(), status.getMeasuredHeight()) + 2 * Style.dp(getContext(), 14);
        blockHeight = clock.getMeasuredHeight() + dtg.getMeasuredHeight() + date.getMeasuredHeight() + 2 * Style.dp(getContext(), 10);
        int room = h - padT - padB - statusHeight - blockHeight - foot.getMeasuredHeight();
        fit = Math.max(0, Math.min(rows.size(), room / rowHeight));
        int none = MeasureSpec.makeMeasureSpec(0, MeasureSpec.EXACTLY);
        for (int i = 0; i < rows.size(); i++) {
            if (i < fit) rows.get(i).measure(exact, MeasureSpec.makeMeasureSpec(rowHeight, MeasureSpec.EXACTLY));
            else rows.get(i).measure(none, none);
        }
    }

    @Override protected void onLayout(boolean changed, int l, int t, int r, int b) {
        int w = r - l;
        int h = b - t;
        int inner = innerWidth(w);
        int x0 = padL + (w - padL - padR - inner) / 2;
        int x1 = x0 + inner;
        int pad = Style.dp(getContext(), 14);

        int yStatus = padT + pad;
        brand.layout(x0, yStatus, x0 + brand.getMeasuredWidth(), yStatus + brand.getMeasuredHeight());
        status.layout(x1 - status.getMeasuredWidth(), yStatus, x1, yStatus + status.getMeasuredHeight());

        int footHeight = foot.getMeasuredHeight();
        boolean noRows = rows.isEmpty();
        int rowsHeight = noRows ? empty.getMeasuredHeight() : fit * rowHeight;
        int free = Math.max(0, h - padT - padB - statusHeight - blockHeight - rowsHeight - footHeight);

        int y = padT + statusHeight + free * 2 / 5;
        clock.layout(x0, y, x1, y + clock.getMeasuredHeight());
        y += clock.getMeasuredHeight() + Style.dp(getContext(), 10);
        dtg.layout(x0, y, x1, y + dtg.getMeasuredHeight());
        y += dtg.getMeasuredHeight() + Style.dp(getContext(), 10);
        date.layout(x0, y, x1, y + date.getMeasuredHeight());

        int yRows = h - padB - footHeight - rowsHeight;
        if (noRows) {
            empty.layout(x0, yRows, x1, yRows + rowsHeight);
        } else {
            empty.layout(0, 0, 0, 0);
            for (int i = 0; i < rows.size(); i++) {
                RowView row = rows.get(i);
                if (i < fit) row.layout(x0, yRows + i * rowHeight, x1, yRows + (i + 1) * rowHeight);
                else row.layout(0, 0, 0, 0);
            }
        }
        foot.layout(x0, h - padB - footHeight, x1, h - padB);
    }

    // ── Gestures: a long press on an empty place, a swipe up anywhere ──

    @Override public boolean onInterceptTouchEvent(MotionEvent e) {
        switch (e.getActionMasked()) {
            case MotionEvent.ACTION_DOWN:
                downX = e.getX();
                downY = e.getY();
                swiping = false;
                longPressed = false;
                break;
            case MotionEvent.ACTION_MOVE:
                if (!swiping && upward(e)) {
                    swiping = true;
                    return true;   // the row under the finger gets a cancel
                }
                break;
            default:
                break;
        }
        return false;
    }

    private boolean upward(MotionEvent e) {
        float up = downY - e.getY();
        return up > 2 * slop && Math.abs(e.getX() - downX) < up;
    }

    @Override public boolean onTouchEvent(MotionEvent e) {
        switch (e.getActionMasked()) {
            case MotionEvent.ACTION_DOWN:
                downX = e.getX();
                downY = e.getY();
                swiping = false;
                longPressed = false;
                handler.postDelayed(longPress, ViewConfiguration.getLongPressTimeout());
                return true;
            case MotionEvent.ACTION_MOVE:
                if (Math.abs(e.getX() - downX) > slop || Math.abs(e.getY() - downY) > slop) handler.removeCallbacks(longPress);
                if (upward(e)) swiping = true;
                return true;
            case MotionEvent.ACTION_UP:
                handler.removeCallbacks(longPress);
                if (swiping && downY - e.getY() > Style.dp(getContext(), 56) && listener != null) listener.onOpenDrawer();
                swiping = false;
                return true;
            case MotionEvent.ACTION_CANCEL:
                handler.removeCallbacks(longPress);
                swiping = false;
                return true;
            default:
                return true;
        }
    }

    @Override protected void onDetachedFromWindow() {
        handler.removeCallbacks(longPress);
        super.onDetachedFromWindow();
    }
}
