package app.wille.launcher;

import android.content.Context;
import android.graphics.Bitmap;
import android.text.Editable;
import android.text.InputType;
import android.text.TextWatcher;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.inputmethod.EditorInfo;
import android.view.inputmethod.InputMethodManager;
import android.widget.AbsListView;
import android.widget.AdapterView;
import android.widget.BaseAdapter;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ListView;
import android.widget.TextView;

import java.util.ArrayList;
import java.util.List;

import app.wille.launcher.logic.AppIndex;
import app.wille.launcher.logic.Entry;

/** The list of every application: a search line, then the names in alphabetical order. */
final class DrawerView extends LinearLayout {
    interface Listener {
        void onOpen(Entry entry);
        void onOptions(Entry entry);
        void onClose();
    }

    private static final int MAX_WIDTH_DP = 640;

    private final TextView count;
    private final EditText search;
    private final ListView list;
    private final Rows rows = new Rows();
    private List<Entry> all = new ArrayList<>();
    private List<Entry> shown = new ArrayList<>();
    private Icons icons;
    private boolean showIcons = true;
    private boolean greyIcons = true;
    private Listener listener;
    private int insetL, insetT, insetR, insetB;

    DrawerView(Context context) {
        super(context);
        setOrientation(VERTICAL);
        setFocusableInTouchMode(true);

        LinearLayout header = new LinearLayout(context);
        header.setOrientation(HORIZONTAL);
        header.setGravity(Gravity.CENTER_VERTICAL);
        header.setPadding(Style.dp(context, 20), Style.dp(context, 14), 0, Style.dp(context, 4));
        TextView title = label(context, 16, Style.INK, 0.25f);
        title.setText("APPLICATIONS");
        header.addView(title, new LayoutParams(0, LayoutParams.WRAP_CONTENT, 1f));
        count = label(context, 12, Style.CYAN, 0.12f);
        header.addView(count);
        TextView close = label(context, 12, Style.MUTED, 0.12f);
        close.setText("CLOSE");
        close.setPadding(Style.dp(context, 18), Style.dp(context, 12), Style.dp(context, 20), Style.dp(context, 12));
        close.setOnClickListener(new OnClickListener() {
            @Override public void onClick(View v) {
                if (listener != null) listener.onClose();
            }
        });
        header.addView(close);
        addView(header);

        search = new EditText(context);
        search.setTypeface(Style.mono(context));
        search.setTextSize(TypedValue.COMPLEX_UNIT_SP, 16);
        search.setTextColor(Style.INK);
        search.setHintTextColor(Style.MUTED);
        search.setHint("SEARCH");
        search.setLetterSpacing(0.1f);
        search.setSingleLine(true);
        search.setBackground(null);
        search.setHighlightColor(0x551EC8F0);
        search.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS);
        search.setImeOptions(EditorInfo.IME_ACTION_GO | EditorInfo.IME_FLAG_NO_EXTRACT_UI);
        search.setPadding(Style.dp(context, 20), Style.dp(context, 10), Style.dp(context, 20), Style.dp(context, 10));
        search.addTextChangedListener(new TextWatcher() {
            @Override public void beforeTextChanged(CharSequence s, int start, int c, int after) {}
            @Override public void onTextChanged(CharSequence s, int start, int before, int c) {}
            @Override public void afterTextChanged(Editable s) {
                refilter();
            }
        });
        search.setOnEditorActionListener(new TextView.OnEditorActionListener() {
            @Override public boolean onEditorAction(TextView v, int actionId, android.view.KeyEvent event) {
                if (!shown.isEmpty() && listener != null) listener.onOpen(shown.get(0));
                return true;
            }
        });
        addView(search);

        View underline = new View(context);
        underline.setBackgroundColor(Style.CYAN);
        LayoutParams underlineParams = new LayoutParams(LayoutParams.MATCH_PARENT, Math.max(1, Style.dp(context, 1)));
        underlineParams.setMargins(Style.dp(context, 12), 0, Style.dp(context, 12), 0);
        addView(underline, underlineParams);

        list = new ListView(context);
        list.setDivider(null);
        list.setSelector(new android.graphics.drawable.ColorDrawable(0));
        list.setOverScrollMode(OVER_SCROLL_NEVER);
        list.setVerticalScrollBarEnabled(false);
        list.setAdapter(rows);
        list.setOnItemClickListener(new AdapterView.OnItemClickListener() {
            @Override public void onItemClick(AdapterView<?> parent, View view, int position, long id) {
                if (listener != null) listener.onOpen(shown.get(position));
            }
        });
        list.setOnItemLongClickListener(new AdapterView.OnItemLongClickListener() {
            @Override public boolean onItemLongClick(AdapterView<?> parent, View view, int position, long id) {
                if (listener != null) listener.onOptions(shown.get(position));
                return true;
            }
        });
        addView(list, new LayoutParams(LayoutParams.MATCH_PARENT, 0, 1f));

        TextView hint = label(context, 10, Style.MUTED, 0.16f);
        hint.setGravity(Gravity.CENTER);
        hint.setText("TAP LAUNCH // HOLD OPTIONS // BACK CLOSE");
        hint.setPadding(0, Style.dp(context, 12), 0, Style.dp(context, 12));
        addView(hint, new LayoutParams(LayoutParams.MATCH_PARENT, LayoutParams.WRAP_CONTENT));
    }

    private static TextView label(Context context, int sp, int color, float spacing) {
        TextView t = new TextView(context);
        t.setTypeface(Style.mono(context));
        t.setTextSize(TypedValue.COMPLEX_UNIT_SP, sp);
        t.setTextColor(color);
        t.setLetterSpacing(spacing);
        t.setSingleLine(true);
        return t;
    }

    void setListener(Listener listener) {
        this.listener = listener;
    }

    void setInsets(int l, int t, int r, int b) {
        insetL = l;
        insetT = t;
        insetR = r;
        insetB = b;
        applyPadding(getWidth());
    }

    private void applyPadding(int width) {
        int extra = Math.max(0, (width - insetL - insetR - Style.dp(getContext(), MAX_WIDTH_DP)) / 2);
        setPadding(insetL + extra, insetT, insetR + extra, insetB);
    }

    @Override protected void onSizeChanged(int w, int h, int oldw, int oldh) {
        super.onSizeChanged(w, h, oldw, oldh);
        if (w != oldw) applyPadding(w);
    }

    /** The applications to list (hidden ones already left out), and how their icons look: grey, color or off. */
    void setApps(List<Entry> visible, Icons icons, String iconMode) {
        all = visible;
        this.icons = icons;
        showIcons = !iconMode.equals("off");
        greyIcons = iconMode.equals("grey");
        refilter();
    }

    private void refilter() {
        shown = AppIndex.search(all, search.getText().toString());
        count.setText(String.valueOf(shown.size()));
        rows.notifyDataSetChanged();
        list.setSelection(0);
    }

    /** Back to a clean state each time it is opened or closed: no text, no keyboard. */
    void reset() {
        search.setText("");
        InputMethodManager imm = (InputMethodManager) getContext().getSystemService(Context.INPUT_METHOD_SERVICE);
        if (imm != null) imm.hideSoftInputFromWindow(search.getWindowToken(), 0);
        requestFocus();
        list.setSelection(0);
    }

    private final class Rows extends BaseAdapter {
        @Override public int getCount() {
            return shown.size();
        }

        @Override public Object getItem(int position) {
            return shown.get(position);
        }

        @Override public long getItemId(int position) {
            return position;
        }

        @Override public View getView(int position, View convert, ViewGroup parent) {
            RowView row;
            if (convert instanceof RowView) {
                row = (RowView) convert;
            } else {
                row = new RowView(parent.getContext());
                row.setLayoutParams(new AbsListView.LayoutParams(AbsListView.LayoutParams.MATCH_PARENT, Style.dp(parent.getContext(), RowView.HEIGHT_DP)));
            }
            Entry entry = shown.get(position);
            Bitmap icon = showIcons && icons != null ? icons.get(entry) : null;
            row.bind("", entry.label, "", icon, greyIcons);
            return row;
        }
    }
}
