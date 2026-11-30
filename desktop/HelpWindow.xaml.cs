using System.ComponentModel;
using System.Diagnostics;
using System.IO;
using System.Windows;
using Microsoft.Win32;

namespace DataBridge.Desktop;

public partial class HelpWindow : Window
{
    private const string GuideUrl = "https://github.com/jeremylongworth-source/Flux/wiki";

    internal static string ExamplePath { get; } = Path.Combine(AppContext.BaseDirectory, "examples", "profile.json");
    internal static string ExampleSourcePath { get; } = Path.Combine(AppContext.BaseDirectory, "examples", "stock.csv");

    private readonly bool canChangePython;

    public HelpWindow(bool canChangePython)
    {
        this.canChangePython = canChangePython;
        InitializeComponent();
        UpdateSetupButtons(checking: false);
    }

    private void LoadExample(object sender, RoutedEventArgs e)
    {
        if (!File.Exists(ExamplePath) || !File.Exists(ExampleSourcePath))
        {
            ShowMessage("The bundled example files are missing. Restore the examples folder beside the application.");
            return;
        }

        DialogResult = true;
    }

    private async void CheckSetup(object sender, RoutedEventArgs e) => await CheckPython();

    private async void ChoosePython(object sender, RoutedEventArgs e)
    {
        if (!canChangePython) return;
        var picker = new OpenFileDialog
        {
            Title = "Choose Python executable",
            Filter = "Windows executable (*.exe)|*.exe"
        };
        if (picker.ShowDialog(this) == true) await CheckPython(picker.FileName);
    }

    private async void UseDefaultPython(object sender, RoutedEventArgs e)
    {
        if (canChangePython) await CheckPython(useDefault: true);
    }

    private async Task CheckPython(string? selected = null, bool useDefault = false)
    {
        UpdateSetupButtons(checking: true);
        var change = "";
        string message;
        try
        {
            if (useDefault)
            {
                PythonRuntime.ClearPreference();
                change = "Default Python restored. ";
            }

            message = await PythonRuntime.CheckSetup(selected);
            if (selected is not null && IsLoaded)
            {
                PythonRuntime.SavePreference(selected);
                change = "Python selection saved. ";
            }
        }
        catch (Exception error) when (error is InvalidOperationException or IOException or UnauthorizedAccessException or Win32Exception)
        {
            message = error.Message;
        }
        finally
        {
            UpdateSetupButtons(checking: false);
        }

        if (IsLoaded) ShowMessage(change + message);
    }

    private void UpdateSetupButtons(bool checking)
    {
        LoadExampleButton.IsEnabled = CheckSetupButton.IsEnabled = !checking;
        ChoosePythonButton.IsEnabled = !checking && canChangePython;
        UseDefaultPythonButton.IsEnabled = !checking && canChangePython && PythonRuntime.HasPreference;
    }

    private void OpenGuide(object sender, RoutedEventArgs e)
    {
        try
        {
            Process.Start(new ProcessStartInfo(GuideUrl) { UseShellExecute = true })?.Dispose();
        }
        catch (Win32Exception)
        {
            ShowMessage($"Could not open the browser. Copy this address: {GuideUrl}");
        }
    }

    private void ShowMessage(string message)
    {
        HelpMessage.Text = message;
        HelpMessage.Visibility = Visibility.Visible;
        HelpMessage.Focus();
        HelpMessage.SelectAll();
    }
}
