"""Signatures of the Android classes that the launcher in android/ calls, and nothing else.

The sandbox that checks this repository has no Android SDK, so test_android.py compiles the
launcher against these stubs: it catches a typo, a wrong type, a missing import, a method that
was never declared. It cannot catch a signature that differs from the real framework, because
the stubs were written from the API reference by hand. The real compile is the GitHub workflow
.github/workflows/android.yml, which builds the APK against the real SDK.
"""
from __future__ import annotations

from pathlib import Path

# package.Class -> (kind line, [members]). A member that is a method signature ending with ";"
# gets a body that throws; anything with "=" or "{" is copied as it is.
T = "{ throw new UnsupportedOperationException(); }"   # the body of a stub method

STUBS: dict[str, tuple[str, list[str]]] = {
    # ── android.os, android.net, android.util, android.provider ──
    "android.os.Bundle": ("public class Bundle", []),
    "android.os.IBinder": ("public interface IBinder", []),
    "android.os.Looper": ("public class Looper", ["public static Looper getMainLooper();"]),
    "android.os.Handler": ("public class Handler", ["public Handler(Looper looper);", "public boolean postDelayed(Runnable r, long delay);", "public void removeCallbacks(Runnable r);"]),
    "android.os.SystemClock": ("public class SystemClock", ["public static long uptimeMillis();"]),
    "android.os.BatteryManager": ("public class BatteryManager", [
        'public static final String EXTRA_LEVEL = "level";', 'public static final String EXTRA_SCALE = "scale";',
        'public static final String EXTRA_STATUS = "status";',
        "public static final int BATTERY_STATUS_CHARGING = 2;", "public static final int BATTERY_STATUS_FULL = 5;"]),
    "android.net.Uri": ("public abstract class Uri", ["public static Uri fromParts(String scheme, String part, String fragment);"]),
    "android.util.DisplayMetrics": ("public class DisplayMetrics", ["public float density;"]),
    "android.util.TypedValue": ("public class TypedValue", [
        "public static final int COMPLEX_UNIT_SP = 2;",
        "public static float applyDimension(int unit, float value, DisplayMetrics metrics);"]),
    "android.provider.Settings": ("public class Settings", [
        'public static final String ACTION_SETTINGS = "android.settings.SETTINGS";',
        'public static final String ACTION_HOME_SETTINGS = "android.settings.HOME_SETTINGS";',
        'public static final String ACTION_APPLICATION_DETAILS_SETTINGS = "android.settings.APPLICATION_DETAILS_SETTINGS";']),
    # ── android.content ──
    "android.content.ComponentName": ("public final class ComponentName", ["public ComponentName(String pkg, String cls);"]),
    "android.content.Intent": ("public class Intent", [
        "public Intent();", "public Intent(String action);", "public Intent(String action, android.net.Uri uri);",
        "public Intent addCategory(String category);", "public Intent setComponent(ComponentName name);",
        "public Intent addFlags(int flags);", "public String getAction();", "public boolean hasCategory(String category);",
        "public int getIntExtra(String name, int fallback);",
        'public static final String ACTION_MAIN = "android.intent.action.MAIN";',
        'public static final String ACTION_DELETE = "android.intent.action.DELETE";',
        'public static final String ACTION_BATTERY_CHANGED = "android.intent.action.BATTERY_CHANGED";',
        'public static final String ACTION_TIME_TICK = "android.intent.action.TIME_TICK";',
        'public static final String ACTION_TIME_CHANGED = "android.intent.action.TIME_SET";',
        'public static final String ACTION_TIMEZONE_CHANGED = "android.intent.action.TIMEZONE_CHANGED";',
        'public static final String ACTION_PACKAGE_ADDED = "android.intent.action.PACKAGE_ADDED";',
        'public static final String ACTION_PACKAGE_REMOVED = "android.intent.action.PACKAGE_REMOVED";',
        'public static final String ACTION_PACKAGE_CHANGED = "android.intent.action.PACKAGE_CHANGED";',
        'public static final String CATEGORY_LAUNCHER = "android.intent.category.LAUNCHER";',
        'public static final String CATEGORY_HOME = "android.intent.category.HOME";',
        "public static final int FLAG_ACTIVITY_NEW_TASK = 0x10000000;",
        "public static final int FLAG_ACTIVITY_RESET_TASK_IF_NEEDED = 0x00200000;"]),
    "android.content.IntentFilter": ("public class IntentFilter", ["public IntentFilter();", "public final void addAction(String action);", "public final void addDataScheme(String scheme);"]),
    "android.content.BroadcastReceiver": ("public abstract class BroadcastReceiver", ["public abstract void onReceive(Context context, Intent intent);"]),
    "android.content.SharedPreferences": ("public interface SharedPreferences", [
        "boolean contains(String key);", "String getString(String key, String fallback);", "boolean getBoolean(String key, boolean fallback);",
        "Editor edit();",
        "public interface Editor { Editor putString(String key, String value); Editor putBoolean(String key, boolean value); void apply(); }"]),
    "android.content.Context": ("public abstract class Context", [
        "public static final int MODE_PRIVATE = 0;", 'public static final String INPUT_METHOD_SERVICE = "input_method";',
        "public abstract SharedPreferences getSharedPreferences(String name, int mode);",
        "public abstract android.content.pm.PackageManager getPackageManager();", "public abstract String getPackageName();",
        "public abstract android.content.res.Resources getResources();", "public abstract android.content.res.AssetManager getAssets();",
        "public abstract Object getSystemService(String name);",
        "public abstract Intent registerReceiver(BroadcastReceiver receiver, IntentFilter filter);",
        "public abstract void unregisterReceiver(BroadcastReceiver receiver);", "public abstract void startActivity(Intent intent);"]),
    "android.content.res.AssetManager": ("public final class AssetManager", []),
    "android.content.res.Resources": ("public class Resources", ["public android.util.DisplayMetrics getDisplayMetrics();"]),
    "android.content.pm.ActivityInfo": ("public class ActivityInfo", ["public String packageName;", "public String name;"]),
    "android.content.pm.ResolveInfo": ("public class ResolveInfo", ["public ActivityInfo activityInfo;", "public CharSequence loadLabel(PackageManager pm);"]),
    "android.content.pm.PackageManager": ("public abstract class PackageManager", [
        "public abstract java.util.List<ResolveInfo> queryIntentActivities(android.content.Intent intent, int flags);",
        "public abstract android.graphics.drawable.Drawable getActivityIcon(android.content.ComponentName name) throws NameNotFoundException;",
        "public static class NameNotFoundException extends Exception { }"]),
    "android.app.Activity": ("public class Activity extends android.content.Context", [
        "protected void onCreate(android.os.Bundle saved);", "protected void onStart();", "protected void onStop();", "protected void onDestroy();",
        "protected void onNewIntent(android.content.Intent intent);", "public void onBackPressed();",
        "public void setContentView(android.view.View view);", "public android.view.Window getWindow();",
        "public final void runOnUiThread(Runnable action);", "public boolean isDestroyed();",
        "public android.content.SharedPreferences getSharedPreferences(String name, int mode);",
        "public android.content.pm.PackageManager getPackageManager();", "public String getPackageName();",
        "public android.content.res.Resources getResources();", "public android.content.res.AssetManager getAssets();",
        "public Object getSystemService(String name);",
        "public android.content.Intent registerReceiver(android.content.BroadcastReceiver receiver, android.content.IntentFilter filter);",
        "public void unregisterReceiver(android.content.BroadcastReceiver receiver);", "public void startActivity(android.content.Intent intent);"]),
    # ── android.animation, android.view.animation ──
    "android.animation.TimeInterpolator": ("public interface TimeInterpolator", ["float getInterpolation(float input);"]),
    "android.view.animation.Interpolator": ("public interface Interpolator extends android.animation.TimeInterpolator", []),
    "android.view.animation.PathInterpolator": ("public class PathInterpolator implements Interpolator", [
        "public PathInterpolator(float x1, float y1, float x2, float y2);", "public float getInterpolation(float input);"]),
    "android.animation.Animator": ("public abstract class Animator", [
        "public void addListener(AnimatorListener listener);", "public void start();", "public void cancel();",
        "public interface AnimatorListener { void onAnimationStart(Animator a); void onAnimationEnd(Animator a); void onAnimationCancel(Animator a); void onAnimationRepeat(Animator a); }"]),
    "android.animation.AnimatorListenerAdapter": ("public abstract class AnimatorListenerAdapter implements Animator.AnimatorListener", [
        "public void onAnimationStart(Animator a) { }", "public void onAnimationEnd(Animator a) { }",
        "public void onAnimationCancel(Animator a) { }", "public void onAnimationRepeat(Animator a) { }"]),
    "android.animation.ValueAnimator": ("public class ValueAnimator extends Animator", [
        "public static ValueAnimator ofFloat(float... values);", "public ValueAnimator setDuration(long duration);",
        "public void setInterpolator(android.animation.TimeInterpolator value);",
        "public void addUpdateListener(AnimatorUpdateListener listener);", "public Object getAnimatedValue();",
        "public interface AnimatorUpdateListener { void onAnimationUpdate(ValueAnimator animation); }"]),
    # ── android.graphics ──
    "android.graphics.Rect": ("public final class Rect", ["public int left, top, right, bottom;", "public Rect(int l, int t, int r, int b);"]),
    "android.graphics.Insets": ("public final class Insets", ["public final int left = 0;", "public final int top = 0;", "public final int right = 0;", "public final int bottom = 0;"]),
    "android.graphics.Path": ("public class Path", ["public void reset();", "public void moveTo(float x, float y);", "public void lineTo(float x, float y);", "public void close();"]),
    "android.graphics.PixelFormat": ("public class PixelFormat", ["public static final int TRANSLUCENT = -3;"]),
    "android.graphics.Typeface": ("public class Typeface", [
        "public static final Typeface MONOSPACE = null;",
        "public static Typeface createFromAsset(android.content.res.AssetManager mgr, String path);"]),
    "android.graphics.ColorFilter": ("public class ColorFilter", []),
    "android.graphics.ColorMatrix": ("public class ColorMatrix", ["public ColorMatrix();", "public void setSaturation(float sat);"]),
    "android.graphics.ColorMatrixColorFilter": ("public class ColorMatrixColorFilter extends ColorFilter", ["public ColorMatrixColorFilter(ColorMatrix matrix);"]),
    "android.graphics.Bitmap": ("public final class Bitmap", [
        "public static Bitmap createBitmap(int w, int h, Config config);", "public int getWidth();", "public int getHeight();",
        "public enum Config { ARGB_8888 }"]),
    "android.graphics.Paint": ("public class Paint", [
        "public static final int ANTI_ALIAS_FLAG = 1;", "public static final int FILTER_BITMAP_FLAG = 2;",
        "public Paint();", "public Paint(int flags);", "public void setColor(int color);", "public void setAlpha(int a);",
        "public ColorFilter setColorFilter(ColorFilter filter);", "public void setStyle(Style style);", "public void setStrokeWidth(float width);",
        "public float getStrokeWidth();", "public void setStrokeJoin(Join join);", "public void setTextAlign(Align align);",
        "public void setTextSize(float size);", "public Typeface setTypeface(Typeface typeface);", "public void setLetterSpacing(float spacing);",
        "public float ascent();", "public float descent();", "public float measureText(String text);",
        "public enum Style { FILL, STROKE }", "public enum Join { MITER, ROUND, BEVEL }", "public enum Align { LEFT, CENTER, RIGHT }"]),
    "android.text.TextPaint": ("public class TextPaint extends android.graphics.Paint", ["public TextPaint(int flags);"]),
    "android.graphics.Canvas": ("public class Canvas", [
        "public Canvas();", "public Canvas(Bitmap bitmap);", "public int save();", "public void restore();",
        "public boolean clipRect(int l, int t, int r, int b);", "public void drawColor(int color);",
        "public void drawRect(float l, float t, float r, float b, Paint paint);", "public void drawPath(Path path, Paint paint);",
        "public void drawText(String text, float x, float y, Paint paint);",
        "public void drawText(CharSequence text, int start, int end, float x, float y, Paint paint);",
        "public void drawBitmap(Bitmap bitmap, float left, float top, Paint paint);"]),
    "android.graphics.drawable.Drawable": ("public abstract class Drawable", [
        "public abstract void draw(android.graphics.Canvas canvas);", "public abstract void setAlpha(int alpha);",
        "public abstract void setColorFilter(android.graphics.ColorFilter filter);", "public abstract int getOpacity();",
        "protected void onBoundsChange(android.graphics.Rect bounds);", "public void setBounds(int l, int t, int r, int b);"]),
    "android.graphics.drawable.ColorDrawable": ("public class ColorDrawable extends Drawable", [
        "public ColorDrawable(int color);", "public void draw(android.graphics.Canvas canvas);", "public void setAlpha(int alpha);",
        "public void setColorFilter(android.graphics.ColorFilter filter);", "public int getOpacity();"]),
    # ── android.text ──
    "android.text.Editable": ("public interface Editable extends CharSequence", []),
    "android.text.TextWatcher": ("public interface TextWatcher", [
        "void beforeTextChanged(CharSequence s, int start, int count, int after);",
        "void onTextChanged(CharSequence s, int start, int before, int count);", "void afterTextChanged(Editable s);"]),
    "android.text.InputType": ("public class InputType", ["public static final int TYPE_CLASS_TEXT = 1;", "public static final int TYPE_TEXT_FLAG_NO_SUGGESTIONS = 0x80000;"]),
    "android.text.Spanned": ("public interface Spanned extends CharSequence", ["int SPAN_EXCLUSIVE_EXCLUSIVE = 33;"]),
    "android.text.SpannableString": ("public class SpannableString implements Spanned", [
        "public SpannableString(CharSequence source);", "public void setSpan(Object what, int start, int end, int flags);",
        "public int length();", "public char charAt(int index);", "public CharSequence subSequence(int start, int end);"]),
    "android.text.style.ForegroundColorSpan": ("public class ForegroundColorSpan", ["public ForegroundColorSpan(int color);"]),
    "android.text.TextUtils": ("public class TextUtils", [
        "public static CharSequence ellipsize(CharSequence text, TextPaint paint, float avail, TruncateAt where);", "public enum TruncateAt { START, MIDDLE, END }"]),
    # ── android.view ──
    "android.view.Gravity": ("public class Gravity", [
        "public static final int CENTER_VERTICAL = 16;", "public static final int CENTER_HORIZONTAL = 1;", "public static final int CENTER = 17;",
        "public static final int BOTTOM = 80;", "public static final int END = 0x00800005;"]),
    "android.view.KeyEvent": ("public class KeyEvent", []),
    "android.view.Window": ("public abstract class Window", ["public abstract void setDecorFitsSystemWindows(boolean decorFitsSystemWindows);", "public abstract void setNavigationBarContrastEnforced(boolean enforced);"]),
    "android.view.WindowInsets": ("public final class WindowInsets", [
        "public static final WindowInsets CONSUMED = null;", "public android.graphics.Insets getInsets(int typeMask);",
        "public static final class Type { public static int systemBars() " + T + " public static int displayCutout() " + T + " public static int ime() " + T + " }"]),
    "android.view.MotionEvent": ("public final class MotionEvent", [
        "public static final int ACTION_DOWN = 0;", "public static final int ACTION_UP = 1;", "public static final int ACTION_MOVE = 2;", "public static final int ACTION_CANCEL = 3;",
        "public final int getActionMasked();", "public final float getX();", "public final float getY();"]),
    "android.view.ViewConfiguration": ("public class ViewConfiguration", [
        "public static ViewConfiguration get(android.content.Context context);", "public int getScaledTouchSlop();", "public static int getLongPressTimeout();"]),
    "android.view.View": ("public class View", [
        "public static final int VISIBLE = 0;", "public static final int GONE = 8;", "public static final int OVER_SCROLL_NEVER = 2;", "public static final int TEXT_ALIGNMENT_VIEW_START = 5;",
        "public View(android.content.Context context);", "public final android.content.Context getContext();",
        "public final int getWidth();", "public final int getHeight();", "public final int getMeasuredWidth();", "public final int getMeasuredHeight();",
        "public void setVisibility(int visibility);", "public void setBackgroundColor(int color);", "public void setBackground(android.graphics.drawable.Drawable background);",
        "public void setOnClickListener(OnClickListener l);", "public void setOnLongClickListener(OnLongClickListener l);", "public void setClickable(boolean clickable);",
        "public void setPadding(int l, int t, int r, int b);", "public void invalidate();", "public void requestLayout();", "public void postInvalidateOnAnimation();",
        "public void setPressed(boolean pressed);", "protected final void setMeasuredDimension(int w, int h);",
        "protected void onMeasure(int widthSpec, int heightSpec);", "protected void onSizeChanged(int w, int h, int oldw, int oldh);",
        "protected void onDraw(android.graphics.Canvas canvas);", "protected void onDetachedFromWindow();", "public boolean onTouchEvent(MotionEvent event);",
        "public void setContentDescription(CharSequence contentDescription);", "public void setLayoutParams(ViewGroup.LayoutParams params);",
        "public ViewGroup.LayoutParams getLayoutParams();", "public void setFocusableInTouchMode(boolean focusableInTouchMode);", "public final boolean requestFocus();",
        "public void setOverScrollMode(int mode);", "public void setVerticalScrollBarEnabled(boolean enabled);",
        "public final void measure(int widthSpec, int heightSpec);", "public void layout(int l, int t, int r, int b);",
        "public void setClipBounds(android.graphics.Rect clipBounds);", "public void addOnLayoutChangeListener(OnLayoutChangeListener listener);",
        "public void removeOnLayoutChangeListener(OnLayoutChangeListener listener);", "public void setOnApplyWindowInsetsListener(OnApplyWindowInsetsListener listener);",
        "public void setTextAlignment(int textAlignment);", "public final android.os.IBinder getWindowToken();",
        "public static int resolveSize(int size, int measureSpec);",
        "public interface OnClickListener { void onClick(View v); }", "public interface OnLongClickListener { boolean onLongClick(View v); }",
        "public interface OnLayoutChangeListener { void onLayoutChange(View v, int left, int top, int right, int bottom, int oldLeft, int oldTop, int oldRight, int oldBottom); }",
        "public interface OnApplyWindowInsetsListener { WindowInsets onApplyWindowInsets(View v, WindowInsets insets); }",
        "public static class MeasureSpec { public static final int UNSPECIFIED = 0; public static final int EXACTLY = 1073741824; public static final int AT_MOST = -2147483648;"
        " public static int makeMeasureSpec(int size, int mode) " + T + " public static int getSize(int spec) " + T + " }",
        "protected View() { }"]),
    "android.view.ViewGroup": ("public abstract class ViewGroup extends View", [
        "public ViewGroup(android.content.Context context);", "protected abstract void onLayout(boolean changed, int l, int t, int r, int b);",
        "public void addView(View child);", "public void addView(View child, ViewGroup.LayoutParams params);", "public void removeView(View view);",
        "public void removeAllViews();", "public boolean onInterceptTouchEvent(MotionEvent ev);",
        "public static class LayoutParams { public static final int MATCH_PARENT = -1; public static final int WRAP_CONTENT = -2; public int width; public int height;"
        " public LayoutParams(int width, int height) { } }",
        "public static class MarginLayoutParams extends LayoutParams { public int bottomMargin; public MarginLayoutParams(int width, int height) { super(width, height); }"
        " public void setMargins(int l, int t, int r, int b) { } }",
        "protected ViewGroup() { }"]),
    "android.view.inputmethod.EditorInfo": ("public class EditorInfo", ["public static final int IME_ACTION_GO = 2;", "public static final int IME_FLAG_NO_EXTRACT_UI = 0x10000000;"]),
    "android.view.inputmethod.InputMethodManager": ("public final class InputMethodManager", ["public boolean hideSoftInputFromWindow(android.os.IBinder windowToken, int flags);"]),
    # ── android.widget ──
    "android.widget.Toast": ("public class Toast", [
        "public static final int LENGTH_SHORT = 0;", "public static Toast makeText(android.content.Context context, CharSequence text, int duration);", "public void show();"]),
    "android.widget.FrameLayout": ("public class FrameLayout extends android.view.ViewGroup", [
        "public FrameLayout(android.content.Context context);", "protected void onLayout(boolean changed, int l, int t, int r, int b);",
        "public static class LayoutParams extends android.view.ViewGroup.MarginLayoutParams { public int gravity;"
        " public LayoutParams(int width, int height) { super(width, height); } public LayoutParams(int width, int height, int gravity) { super(width, height); } }"]),
    "android.widget.LinearLayout": ("public class LinearLayout extends android.view.ViewGroup", [
        "public static final int HORIZONTAL = 0;", "public static final int VERTICAL = 1;", "public LinearLayout(android.content.Context context);",
        "protected void onLayout(boolean changed, int l, int t, int r, int b);", "public void setOrientation(int orientation);", "public void setGravity(int gravity);",
        "public static class LayoutParams extends android.view.ViewGroup.MarginLayoutParams { public LayoutParams(int width, int height) { super(width, height); } public LayoutParams(int width, int height, float weight) { super(width, height); } }"]),
    "android.widget.TextView": ("public class TextView extends android.view.View", [
        "public TextView(android.content.Context context);", "protected TextView() { }", "public void setTypeface(android.graphics.Typeface tf);", "public void setTextSize(int unit, float size);",
        "public void setTextColor(int color);", "public void setLetterSpacing(float letterSpacing);", "public void setSingleLine(boolean singleLine);",
        "public void setIncludeFontPadding(boolean includepad);", "public final void setText(CharSequence text);", "public void setGravity(int gravity);",
        "public void setMinHeight(int minPixels);", "public final void setHint(CharSequence hint);", "public final void setHintTextColor(int color);",
        "public void setHighlightColor(int color);", "public void setInputType(int type);", "public void setImeOptions(int imeOptions);",
        "public void addTextChangedListener(android.text.TextWatcher watcher);", "public void setOnEditorActionListener(OnEditorActionListener l);",
        "public CharSequence getText();", "public void setEllipsize(android.text.TextUtils.TruncateAt where);",
        "public interface OnEditorActionListener { boolean onEditorAction(TextView v, int actionId, android.view.KeyEvent event); }"]),
    "android.widget.EditText": ("public class EditText extends TextView", ["public EditText(android.content.Context context);", "public android.text.Editable getText();"]),
    "android.widget.Adapter": ("public interface Adapter", [
        "int getCount();", "Object getItem(int position);", "long getItemId(int position);", "android.view.View getView(int position, android.view.View convertView, android.view.ViewGroup parent);"]),
    "android.widget.ListAdapter": ("public interface ListAdapter extends Adapter", []),
    "android.widget.BaseAdapter": ("public abstract class BaseAdapter implements ListAdapter", ["public void notifyDataSetChanged();"]),
    "android.widget.AdapterView": ("public abstract class AdapterView<T extends Adapter> extends android.view.ViewGroup", [
        "public AdapterView(android.content.Context context);", "protected AdapterView() { }", "public void setOnItemClickListener(OnItemClickListener listener);",
        "public void setOnItemLongClickListener(OnItemLongClickListener listener);", "public abstract void setSelection(int position);",
        "public interface OnItemClickListener { void onItemClick(AdapterView<?> parent, android.view.View view, int position, long id); }",
        "public interface OnItemLongClickListener { boolean onItemLongClick(AdapterView<?> parent, android.view.View view, int position, long id); }"]),
    "android.widget.AbsListView": ("public abstract class AbsListView extends AdapterView<ListAdapter>", [
        "public AbsListView(android.content.Context context);", "protected AbsListView() { }", "public void setSelector(android.graphics.drawable.Drawable sel);",
        "public static class LayoutParams extends android.view.ViewGroup.LayoutParams { public LayoutParams(int w, int h) { super(w, h); } }"]),
    "android.widget.ListView": ("public class ListView extends AbsListView", [
        "public ListView(android.content.Context context);", "protected void onLayout(boolean changed, int l, int t, int r, int b);",
        "public void setDivider(android.graphics.drawable.Drawable divider);", "public void setAdapter(ListAdapter adapter);", "public void setSelection(int position);"]),
}

THROW = T


def _member(line: str, kind: str, name: str) -> str:
    text = line.strip()
    if "{" in text or "=" in text or not text.endswith(";") or "(" not in text:
        return text
    if "interface" in kind or text.startswith("public abstract") or text.startswith("protected abstract") or text.startswith("abstract"):
        return text
    short = name.rsplit(".", 1)[-1]
    if text.startswith(("public " + short + "(", short + "(")):
        return text[:-1] + " { super_ok(); }".replace("super_ok();", "")
    return text[:-1] + " " + THROW


def generate(dest: Path) -> list[Path]:
    """Writes one .java file per stub class under dest and returns the paths."""
    written = []
    for full, (kind, members) in STUBS.items():
        package, _, short = full.rpartition(".")
        path = dest.joinpath(*package.split("."), short + ".java")
        path.parent.mkdir(parents=True, exist_ok=True)
        body = "\n".join("    " + _member(m, kind, full) for m in members)
        path.write_text(f"package {package};\n\n@SuppressWarnings({{\"all\"}})\n{kind} {{\n{body}\n}}\n", encoding="utf-8")
        written.append(path)
    return written
