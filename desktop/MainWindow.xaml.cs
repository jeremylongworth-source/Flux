using System.ComponentModel;
using System.Diagnostics;
using System.Globalization;
using System.IO;
using System.Text.Json;
using System.Text.Json.Nodes;
using System.Windows;
using System.Windows.Automation.Peers;
using System.Windows.Input;
using Microsoft.Win32;

namespace DataBridge.Desktop;

public partial class MainWindow : Window
{
    private async void ShowHelp(object sender, ExecutedRoutedEventArgs e)
    {
        if (new HelpWindow(canChangePython: !operationRunning) { Owner = this }.ShowDialog() != true) return;
        if (operationRunning)
        {
            Announce("Wait for the current operation to finish before loading the example.");
            Status.Focus();
            return;
        }

        await LoadProfileFile(HelpWindow.ExamplePath, HelpWindow.ExampleSourcePath);
    }

    private void FocusStatusOnF6(object sender, KeyEventArgs e)
    {
        if (e.Key == Key.F6 && Keyboard.Modifiers == ModifierKeys.None)
            e.Handled = Status.Focus();
    }

    private static readonly JsonSerializerOptions Pretty = new() { WriteIndented = true };
    private JsonObject? profile;
    private Mapping[] mappings = [];
    private string appliedJson = "";
    private string? savedProfile;
    private string? exportedRequest;
    private bool operationRunning;
    private const int ReviewPageSize = 100;
    private (string File, int First)? reviewPage;

    public MainWindow()
    {
        InitializeComponent();
        Closing += (_, args) =>
        {
            if (operationRunning)
            {
                args.Cancel = true;
                Announce("Flux is still working. Wait for the operation to finish before closing.");
                return;
            }
            args.Cancel = !CanDiscardProfile();
        };
    }

    private void JobInputChanged(object sender, System.Windows.Controls.TextChangedEventArgs e)
    {
        if (sender == Job && FirstOutputRecord is not null)
            FirstOutputRecord.Text = "1";
        if (Report is null || Report.Text.Length == 0) return;
        Report.Clear();
        Announce("Source file or job directory changed. Run the review action again for current results.");
    }

    private void PickSource(object sender, RoutedEventArgs e)
    {
        var picker = new OpenFileDialog { Filter = "Delimited files (*.csv;*.tsv)|*.csv;*.tsv|All files|*.*" };
        if (picker.ShowDialog(this) == true) Source.Text = picker.FileName;
    }

    private void PickJob(object sender, RoutedEventArgs e)
    {
        var picker = new OpenFolderDialog { Title = "Select an existing PMGate Flux job" };
        if (picker.ShowDialog(this) == true) Job.Text = picker.FolderName;
    }

    private void PickJobParent(object sender, RoutedEventArgs e) => PickNewFolderParent(Job, "job");

    private void PickHandoffParent(object sender, RoutedEventArgs e) => PickNewFolderParent(Handoff, "handoff");

    private void PickNewFolderParent(System.Windows.Controls.TextBox destination, string purpose)
    {
        var picker = new OpenFolderDialog { Title = $"Select the parent of the new {purpose} folder" };
        if (picker.ShowDialog(this) != true) return;
        var parent = picker.FolderName;
        destination.Text = Path.EndsInDirectorySeparator(parent) ? parent : parent + Path.DirectorySeparatorChar;
        destination.Focus();
        destination.CaretIndex = destination.Text.Length;
        Announce($"Enter the new {purpose} folder name after the selected path.");
    }

    private async void OpenProfile(object sender, RoutedEventArgs e)
    {
        var picker = new OpenFileDialog { Filter = "JSON profile (*.json)|*.json" };
        if (picker.ShowDialog(this) == true) await LoadProfileFile(picker.FileName);
    }

    private async Task LoadProfileFile(string path, string? exampleSource = null)
    {
        if (!CanDiscardProfile()) return;
        var exampleLoaded = false;
        await Execute(async () =>
        {
            LoadProfile((await Run("inspect-profile", path))["profile"]!.AsObject());
            savedProfile = appliedJson;
            if (exampleSource is null) return;

            Source.Text = exampleSource;
            Job.Clear();
            Report.Clear();
            exampleLoaded = true;
        });

        if (!exampleLoaded) return;
        ReviewJobTab.IsSelected = true;
        ReviewJobTab.Focus();
        Announce("Example profile and inventory loaded. Choose Preview to check the rows.");
    }

    private void ProfileJsonChanged(object sender, System.Windows.Controls.TextChangedEventArgs e)
    {
        var message = Profile.Text == appliedJson ? "" : "Unapplied profile JSON. Select Apply JSON to use these edits.";
        if (ProfileEditState.Text == message) return;
        ProfileEditState.Text = message;
        UIElementAutomationPeer.CreatePeerForElement(ProfileEditState)?.RaiseAutomationEvent(AutomationEvents.LiveRegionChanged);
    }

    private bool CanDiscardProfile() => !HasUnsavedProfile() ||
        MessageBox.Show(this, "Discard unsaved profile changes?", Title,
            MessageBoxButton.YesNo, MessageBoxImage.Question, MessageBoxResult.No) == MessageBoxResult.Yes;

    private bool HasUnsavedProfile()
    {
        if (Profile.Text != appliedJson) return true;
        if (profile is null) return false;
        try { return CurrentProfile() != savedProfile; }
        catch (InvalidOperationException) { return true; }
    }

    private async void ApplyJson(object sender, RoutedEventArgs e) => await Execute(async () =>
    {
        if (profile is not null && SerializeMappingGrid() != appliedJson &&
            MessageBox.Show(this, "Replace the mapping grid edits with the profile JSON?", Title,
                MessageBoxButton.YesNo, MessageBoxImage.Question, MessageBoxResult.No) != MessageBoxResult.Yes)
        {
            Announce("Profile JSON was not applied. Mapping grid edits are still in place.");
            return;
        }
        await WithProfile(Profile.Text, async path =>
            LoadProfile((await Run("inspect-profile", path))["profile"]!.AsObject()));
    });

    private void LoadProfile(JsonObject document)
    {
        profile = document;
        mappings = document["mappings"]!.AsArray().Select(entry => new Mapping
        {
            Target = entry!["target"]!.GetValue<string>(), Source = entry["source"]!.GetValue<string>(),
            Trim = entry["trim"]!.GetValue<bool>()
        }).ToArray();
        Mappings.ItemsSource = mappings;
        Profile.Text = appliedJson = document.ToJsonString(Pretty);
        Announce("Profile validated and loaded.");
    }

    private string CurrentProfile()
    {
        if (Profile.Text != appliedJson)
            throw new InvalidOperationException("Apply the profile JSON changes before using the profile.");
        return SerializeMappingGrid();
    }

    private string SerializeMappingGrid()
    {
        var current = profile ?? throw new InvalidOperationException("Open a profile or apply profile JSON first.");
        if (!Mappings.CommitEdit(System.Windows.Controls.DataGridEditingUnit.Cell, true) ||
            !Mappings.CommitEdit(System.Windows.Controls.DataGridEditingUnit.Row, true))
            throw new InvalidOperationException("Finish editing the mapping cell.");
        var entries = current["mappings"]!.AsArray();
        for (var i = 0; i < mappings.Length; i++)
        {
            entries[i]!["source"] = mappings[i].Source;
            entries[i]!["trim"] = mappings[i].Trim;
        }
        return current.ToJsonString(Pretty);
    }

    private static async Task WithProfile(string content, Func<string, Task> action)
    {
        var path = Path.GetTempFileName();
        try
        {
            await File.WriteAllTextAsync(path, content);
            await action(path);
        }
        finally { File.Delete(path); }
    }

    private async void ValidateProfile(object sender, RoutedEventArgs e) => await Execute(async () =>
    {
        await WithProfile(CurrentProfile(), async path =>
        {
            var result = await Run("inspect-profile", path);
            Profile.Text = appliedJson = CurrentProfile();
            Announce($"Profile validated. SHA-256 {result["profile_sha256"]}");
        });
    });

    private async void SaveProfile(object sender, RoutedEventArgs e) => await Execute(async () =>
    {
        var content = CurrentProfile();
        await WithProfile(content, async path =>
        {
            await Run("inspect-profile", path);
            var picker = new SaveFileDialog { Filter = "JSON profile (*.json)|*.json", FileName = "profile.json",
                AddExtension = true, DefaultExt = ".json", OverwritePrompt = false };
            if (picker.ShowDialog(this) != true)
            {
                Announce("Profile save canceled.");
                return;
            }
            File.Copy(path, picker.FileName, overwrite: false);
            Profile.Text = appliedJson = savedProfile = content;
            Announce($"Validated profile saved to {picker.FileName}.");
        });
    });

    private async void Preview(object sender, RoutedEventArgs e) => await RunJob("preview");
    private async void Map(object sender, RoutedEventArgs e) => await RunJob("map");
    private async void Verify(object sender, RoutedEventArgs e) => await RunJob("verify");

    private async Task RunJob(string verb) => await Execute(async () =>
    {
        Report.Clear();
        var source = Absolute(Source.Text, "a source file");
        var target = verb switch
        {
            "preview" => "--sample",
            "map" => NewOutputFolder(Job.Text, "job"),
            _ => Absolute(Job.Text, "a job directory")
        };
        await WithProfile(CurrentProfile(), async path =>
        {
            var result = await Run(verb, source, path, target);
            Report.Text = result.ToJsonString(Pretty);
            var outcome = verb == "map" ? $"Job saved to {target}." : $"{verb} complete.";
            Announce($"{outcome} Accepted: {result["accepted_rows"]}. Excluded: {result["quarantined_rows"]}.");
        });
    }, verb switch
    {
        "preview" => "Previewing the source with the current profile…",
        "map" => "Mapping the source into a new job…",
        _ => "Verifying the job against the source and profile…"
    });

    private async void ShowSummary(object sender, RoutedEventArgs e) => await Execute(async () =>
    {
        Report.Clear();
        var job = Absolute(Job.Text, "a job directory");
        await using var file = File.OpenRead(Path.Combine(job, "job-manifest.json"));
        var buffer = new byte[65537];
        var length = await file.ReadAtLeastAsync(buffer, buffer.Length, false);
        if (length == buffer.Length) throw new InvalidOperationException("Job manifest exceeds 64 KiB.");
        using var manifest = JsonDocument.Parse(buffer.AsMemory(0, length));
        if (manifest.RootElement.ValueKind != JsonValueKind.Object)
            throw new InvalidOperationException("The job manifest must be a JSON object.");
        Report.Text = JsonSerializer.Serialize(manifest.RootElement, Pretty);
        Announce("Job summary displayed. Use Verify job to check it against the source and profile.");
    });

    private async void ShowAccepted(object sender, RoutedEventArgs e) => await ShowRows("accepted.jsonl");
    private async void ShowQuarantine(object sender, RoutedEventArgs e) => await ShowRows("quarantine.jsonl");
    private async void ShowIssues(object sender, RoutedEventArgs e) => await ShowRows("issues.jsonl");

    private void ReviewPositionChanged(object sender, System.Windows.Controls.TextChangedEventArgs e)
    {
        reviewPage = null;
        if (PreviousPage is not null) PreviousPage.IsEnabled = false;
        if (NextPage is not null) NextPage.IsEnabled = false;
    }

    private async void ShowPreviousPage(object sender, RoutedEventArgs e) =>
        await MoveReviewPage(-ReviewPageSize, PreviousPage);

    private async void ShowNextPage(object sender, RoutedEventArgs e) =>
        await MoveReviewPage(ReviewPageSize, NextPage);

    private async Task MoveReviewPage(int offset, System.Windows.Controls.Button button)
    {
        if (!button.IsEnabled || reviewPage is not { } page) return;
        FirstOutputRecord.Text = Math.Max(1, page.First + offset).ToString(CultureInfo.InvariantCulture);
        await ShowRows(page.File);
        if (IsActive && !button.IsEnabled) FirstOutputRecord.Focus();
    }

    private async Task ShowRows(string name) => await Execute(async () =>
    {
        Report.Clear();
        var displayName = name switch
        {
            "accepted.jsonl" => "accepted records",
            "quarantine.jsonl" => "excluded records",
            "issues.jsonl" => "validation issues",
            _ => name
        };
        if (!int.TryParse(FirstOutputRecord.Text, NumberStyles.None, CultureInfo.InvariantCulture, out var first) || first < 1)
            throw new InvalidOperationException("Enter a positive first output record number.");
        var job = Absolute(Job.Text, "a job directory");
        if (!File.Exists(Path.Combine(job, "job-manifest.json")))
            throw new InvalidOperationException("Select a job with a published manifest.");
        using var reader = File.OpenText(Path.Combine(job, name));
        for (var skipped = 1; skipped < first && await reader.ReadLineAsync() is not null; skipped++) { }
        var rows = new List<string>();
        while (rows.Count < ReviewPageSize && await reader.ReadLineAsync() is { } row) rows.Add(row);
        Report.Text = string.Join(Environment.NewLine, rows);
        if (rows.Count == 0)
        {
            Announce($"No {displayName} at or after position {first}.");
            return;
        }
        var last = (long)first + rows.Count - 1;
        reviewPage = (name, first);
        PreviousPage.IsEnabled = first > 1;
        NextPage.IsEnabled = rows.Count == ReviewPageSize && last < int.MaxValue && await reader.ReadLineAsync() is not null;
        var next = NextPage.IsEnabled ? $" Select Next page to continue from record {last + 1}." : "";
        Announce($"Showing records {first}–{last} from {displayName}.{next} Use Verify job to check artifacts against source and profile.");
    });

    private async void Export(object sender, RoutedEventArgs e) => await Execute(async () =>
    {
        exportedRequest = null;
        CopyRequestButton.IsEnabled = OpenHandoffButton.IsEnabled = false;
        if (!int.TryParse(Record.Text, NumberStyles.None, CultureInfo.InvariantCulture, out var row) || row < 1)
            throw new InvalidOperationException("Enter a positive source record number.");
        var destination = NewOutputFolder(Handoff.Text, "handoff");
        var arguments = new List<string> { "export-calcbench", Absolute(Job.Text, "a job directory"),
            row.ToString(CultureInfo.InvariantCulture), destination };
        if (AllowQuarantine.IsChecked == true) arguments.Add("--allow-quarantine");
        await Run(arguments.ToArray());
        exportedRequest = Path.Combine(destination, "request.json");
        CopyRequestButton.IsEnabled = OpenHandoffButton.IsEnabled = true;
        Announce($"Quantix request and lineage saved to {destination}. Copy the request path to continue in Quantix.");
    }, "Exporting the Quantix request…");

    private void CopyRequestPath(object sender, RoutedEventArgs e)
    {
        if (!File.Exists(exportedRequest))
        {
            CopyRequestButton.IsEnabled = false;
            Announce("The exported request has moved or been removed. Export again to copy a new path.");
            return;
        }

        try
        {
            Clipboard.SetText(exportedRequest!);
            Announce("Request path copied. In Quantix, choose Import copied request.");
        }
        catch (System.Runtime.InteropServices.ExternalException)
        {
            Announce("Could not copy the path. Choose Open handoff folder to find request.json for Quantix.");
        }
    }

    private void OpenHandoffFolder(object sender, RoutedEventArgs e)
    {
        var folder = Path.GetDirectoryName(exportedRequest);
        if (!Directory.Exists(folder))
        {
            exportedRequest = null;
            CopyRequestButton.IsEnabled = OpenHandoffButton.IsEnabled = false;
            Announce("The handoff folder has moved or been removed. Export again to open a new folder.");
            return;
        }

        try
        {
            Process.Start(new ProcessStartInfo(folder) { UseShellExecute = true })?.Dispose();
            Announce($"Opened handoff folder {folder}.");
        }
        catch (Win32Exception)
        {
            Announce($"Could not open the handoff folder. In File Explorer, open {folder}.");
        }
    }

    private async Task Execute(Func<Task> action, string progress = "Working…")
    {
        var focused = Keyboard.FocusedElement as UIElement;
        operationRunning = true;
        JobInputs.IsEnabled = Workspace.IsEnabled = false;
        Announce(progress);
        try { await action(); }
        catch (Exception error) { Announce(error.Message); }
        finally
        {
            operationRunning = false;
            JobInputs.IsEnabled = Workspace.IsEnabled = true;
            if (IsActive && focused is { IsVisible: true, IsEnabled: true }) focused.Focus();
        }
    }

    private void Announce(string message)
    {
        Status.Text = message switch
        {
            "QUARANTINE_REQUIRES_OPT_IN" =>
                "This job contains excluded records. Confirm partial export to continue.",
            "INCONSISTENT_JOB_METADATA" =>
                "Job details do not match its output records. Verify the job before exporting.",
            "ACCEPTED_RECORD_NOT_FOUND" =>
                "The selected source record is not an accepted record.",
            _ => message
        };
        UIElementAutomationPeer.CreatePeerForElement(Status)?.RaiseAutomationEvent(AutomationEvents.LiveRegionChanged);
    }

    private static string NewOutputFolder(string input, string purpose)
    {
        var path = Path.TrimEndingDirectorySeparator(Path.GetFullPath(Absolute(input, $"a new {purpose} directory")));
        if (Path.Exists(path))
            throw new InvalidOperationException($"Choose a new {purpose} folder. The selected path already exists.");
        if (!Directory.Exists(Path.GetDirectoryName(path)))
            throw new InvalidOperationException($"Choose an existing parent folder for the new {purpose} folder.");
        return path;
    }

    private static string Absolute(string path, string label) => Path.IsPathFullyQualified(path.Trim()) ?
        path.Trim() : throw new InvalidOperationException($"Enter an absolute path for {label}.");

    private static async Task<JsonObject> Run(params string[] arguments)
    {
        var script = PythonRuntime.FindEngine();
        var start = PythonRuntime.CreateStartInfo();
        start.ArgumentList.Add("-B");
        start.ArgumentList.Add(script);
        foreach (var argument in arguments) start.ArgumentList.Add(argument);
        using (var process = PythonRuntime.Start(start))
        {
            var output = process.StandardOutput.ReadToEndAsync();
            var errors = process.StandardError.ReadToEndAsync();
            using var timeout = new CancellationTokenSource(TimeSpan.FromMinutes(1));
            try
            {
                await process.WaitForExitAsync(timeout.Token);
            }
            catch (OperationCanceledException) when (timeout.IsCancellationRequested)
            {
                try { process.Kill(entireProcessTree: true); }
                catch (InvalidOperationException) { }
                await process.WaitForExitAsync();
                throw new InvalidOperationException("Flux engine timed out. Check the output folder before retrying.");
            }
            var raw = await output;
            var diagnostics = (await errors).Trim();
            var result = string.IsNullOrWhiteSpace(raw) ? new JsonObject() : JsonNode.Parse(raw)!.AsObject();
            if (process.ExitCode is not (0 or 1))
                throw new InvalidOperationException(result["error"]?.ToString() ?? $"DataBridge exited {process.ExitCode}. {diagnostics}");
            return result;
        }
    }

    public sealed class Mapping
    {
        public required string Target { get; init; }
        public required string Source { get; set; }
        public bool Trim { get; set; }
    }
}
