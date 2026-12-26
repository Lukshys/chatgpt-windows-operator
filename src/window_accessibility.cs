// Read-only subset of the Windows Operator UI Automation helper by Lukshys.
using System;
using System.Collections.Generic;
using System.Globalization;
using System.Runtime.InteropServices;
using System.Web.Script.Serialization;
using System.Windows;
using System.Windows.Automation;

public static class WindowAccessibility
{
    [DllImport("user32.dll")]
    private static extern uint GetWindowThreadProcessId(IntPtr hwnd, out int processId);
    [DllImport("user32.dll")]
    private static extern IntPtr GetForegroundWindow();
    [DllImport("user32.dll")]
    private static extern IntPtr SetThreadDpiAwarenessContext(IntPtr context);
    [DllImport("user32.dll")]
    private static extern IntPtr WindowFromPoint(Pixel point);
    [DllImport("user32.dll")]
    private static extern IntPtr GetAncestor(IntPtr hwnd, uint flag);

    [StructLayout(LayoutKind.Sequential)]
    private struct Pixel { public int X, Y; }

    public static string Inspect(long handle, int processId, bool withPoints)
    {
        var hwnd = new IntPtr(handle);
        if (SetThreadDpiAwarenessContext(new IntPtr(-4)) == IntPtr.Zero)
            throw new InvalidOperationException("UI Automation DPI context unavailable");
        RequireForeground(hwnd, processId);
        var root = AutomationElement.FromHandle(hwnd);
        if (root == null || root.Current.ProcessId != processId)
            throw new InvalidOperationException("Window identity changed");
        var output = Controls(root, hwnd, processId, withPoints);
        RequireForeground(hwnd, processId);
        return new JavaScriptSerializer().Serialize(output);
    }

    public static string ReadFocusedText(long handle, int processId)
    {
        var hwnd = new IntPtr(handle);
        RequireForeground(hwnd, processId);
        var root = AutomationElement.FromHandle(hwnd);
        var field = AutomationElement.FocusedElement;
        RequireEditable(root, field, processId);
        object pattern;
        string value;
        if (field.TryGetCurrentPattern(ValuePattern.Pattern, out pattern))
        {
            var editable = (ValuePattern)pattern;
            if (editable.Current.IsReadOnly) throw new InvalidOperationException("Read-only field");
            value = editable.Current.Value;
        }
        else if (field.TryGetCurrentPattern(TextPattern.Pattern, out pattern))
        {
            var range = ((TextPattern)pattern).DocumentRange;
            var readOnly = range.GetAttributeValue(TextPattern.IsReadOnlyAttribute);
            if (!(readOnly is bool) || (bool)readOnly) throw new InvalidOperationException("Read-only field");
            value = range.GetText(513);
        }
        else throw new InvalidOperationException("Text unavailable");

        RequireForeground(hwnd, processId);
        RequireEditable(root, field, processId);
        if (!field.Equals(AutomationElement.FocusedElement))
            throw new InvalidOperationException("Focused control changed");
        bool truncated = value.Length > 512;
        if (truncated) value = value.Substring(0, char.IsHighSurrogate(value[511]) ? 511 : 512);
        return new JavaScriptSerializer().Serialize(new { control_id = ControlId(field), value, truncated });
    }

    private static void RequireEditable(AutomationElement root, AutomationElement field, int processId)
    {
        if (root == null || field == null) throw new InvalidOperationException("Missing editor");
        var current = field.Current;
        if (current.IsPassword || !current.IsEnabled || current.IsOffscreen || !current.HasKeyboardFocus ||
            (current.ControlType != ControlType.Edit && current.ControlType != ControlType.Document))
            throw new InvalidOperationException("Unsupported editor");
        var cursor = field;
        for (int level = 0; cursor != null && level < 24; level++)
        {
            if (cursor.Current.IsPassword || cursor.Current.ProcessId != processId) break;
            if (cursor.Equals(root)) return;
            cursor = TreeWalker.RawViewWalker.GetParent(cursor);
        }
        throw new InvalidOperationException("Editor outside approved window");
    }

    private static string ControlId(AutomationElement element)
    {
        int[] id = element.GetRuntimeId();
        return id == null ? "" : "uia:" + string.Join(",", Array.ConvertAll(id,
            part => part.ToString(CultureInfo.InvariantCulture)));
    }

    private static bool Contains(AutomationElement target, AutomationElement hit, int pid)
    {
        for (int level = 0; hit != null && level < 20; level++)
        {
            if (hit.Current.ProcessId != pid) return false;
            if (target.Equals(hit)) return true;
            hit = TreeWalker.RawViewWalker.GetParent(hit);
        }
        return false;
    }

    private static void RequireForeground(IntPtr hwnd, int pid)
    {
        int actualPid;
        GetWindowThreadProcessId(hwnd, out actualPid);
        if (GetForegroundWindow() != hwnd || actualPid != pid)
            throw new InvalidOperationException("Window is no longer foreground");
    }

    private static bool ClickablePixel(IntPtr hwnd, int pid, AutomationElement target, out Pixel pixel)
    {
        var bounds = target.Current.BoundingRectangle;
        if (!bounds.IsEmpty && bounds.Width >= 2 && bounds.Height >= 2 &&
            TryPixel(hwnd, pid, target, new Point(Math.Floor(bounds.Left + bounds.Width / 2),
                     Math.Floor(bounds.Top + bounds.Height / 2)), out pixel))
            return true;
        Point point;
        pixel = new Pixel();
        return target.TryGetClickablePoint(out point) && TryPixel(hwnd, pid, target, point, out pixel);
    }

    private static bool TryPixel(IntPtr hwnd, int pid, AutomationElement target, Point point, out Pixel pixel)
    {
        pixel = new Pixel();
        if (double.IsNaN(point.X) || double.IsNaN(point.Y) ||
            point.X < int.MinValue || point.X > int.MaxValue ||
            point.Y < int.MinValue || point.Y > int.MaxValue)
            return false;
        pixel = new Pixel { X = (int)Math.Round(point.X), Y = (int)Math.Round(point.Y) };
        var rounded = new Point(pixel.X, pixel.Y);
        return GetAncestor(WindowFromPoint(pixel), 2) == hwnd &&
            Contains(target, AutomationElement.FromPoint(rounded), pid);
    }

    private static IEnumerable<AutomationElement> InspectableControls(AutomationElement root, int pid)
    {
        var queue = new Queue<Tuple<AutomationElement, int>>();
        queue.Enqueue(Tuple.Create(root, 0));
        int visited = 0;
        while (queue.Count > 0 && visited++ < 400)
        {
            var item = queue.Dequeue();
            var node = item.Item1;
            int depth = item.Item2;
            bool include = false;
            try
            {
                var current = node.Current;
                if (current.ProcessId != pid || current.IsPassword) continue;
                ControlType kind = current.ControlType;
                include = depth != 0 && !current.IsOffscreen &&
                    (!string.IsNullOrEmpty(current.AutomationId) || kind == ControlType.Edit ||
                     kind == ControlType.Document || (ClickTarget(kind) && !string.IsNullOrEmpty(current.Name)));
                if (depth < 8)
                {
                    var child = TreeWalker.ControlViewWalker.GetFirstChild(node);
                    int siblings = 0;
                    while (child != null && siblings++ < 200 && queue.Count < 400)
                    {
                        queue.Enqueue(Tuple.Create(child, depth + 1));
                        child = TreeWalker.ControlViewWalker.GetNextSibling(child);
                    }
                }
            }
            catch (ElementNotAvailableException) { }
            if (include) yield return node;
        }
    }

    private static bool ClickTarget(ControlType kind)
    {
        return kind == ControlType.Button || kind == ControlType.Edit || kind == ControlType.Hyperlink
            || kind == ControlType.TabItem || kind == ControlType.CheckBox;
    }

    private static object Controls(AutomationElement root, IntPtr hwnd, int pid, bool withPoints)
    {
        var output = new List<object>();
        foreach (var node in InspectableControls(root, pid))
        {
            try
            {
                var current = node.Current;
                if (current.ProcessId != pid || current.IsPassword || current.IsOffscreen) continue;
                var control = new Dictionary<string, object> {
                    { "control_id", ControlId(node) }, { "automation_id", Limit(current.AutomationId) },
                    { "name", current.ControlType == ControlType.Edit || current.ControlType == ControlType.Document
                        ? "" : Limit(current.Name) }, { "control_type", current.ControlType.ProgrammaticName },
                    { "enabled", current.IsEnabled }, { "offscreen", false }, { "focused", current.HasKeyboardFocus }
                };
                if (withPoints && current.IsEnabled && ClickTarget(current.ControlType))
                {
                    RequireForeground(hwnd, pid);
                    Pixel pixel;
                    if (ClickablePixel(hwnd, pid, node, out pixel))
                        control["screen_point"] = new { x = pixel.X, y = pixel.Y };
                }
                output.Add(control);
                if (output.Count == 60) break;
            }
            catch (ElementNotAvailableException) { }
        }
        return output;
    }

    private static string Limit(string value)
    {
        return value == null ? "" : value.Substring(0, Math.Min(160, value.Length));
    }
}
