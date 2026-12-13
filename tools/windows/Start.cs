// Llançador de Windows. La carpeta es pot moure sencera, també a rutes amb espais.
using System;
using System.Diagnostics;
using System.IO;
using System.Windows.Forms;

internal static class Start {
    [STAThread]
    static int Main(string[] args) {
        string root = AppDomain.CurrentDomain.BaseDirectory;
        string app = Path.Combine(root, "app");
        string runtime = Path.Combine(root, "runtime", "pythonw.exe");
        string options = "-I -B r1_MuscleDecode.pyw --config local.yaml";
#if DEMO
        options += " --demo --demo-compartiments";
#endif
        bool check = args.Length == 1 && args[0] == "--check";
        try {
            if (check) {
                options = "-I -B check.py";
            } else if (args.Length != 0) {
                if (args.Length != 1 || !Directory.Exists(args[0]))
                    throw new ArgumentException("Arrossega una sola carpeta DICOM.");
                string folder = Path.GetFullPath(args[0]);
                options += " \"" + Path.Combine(folder, ".") + "\"";
            }
            var info = new ProcessStartInfo(runtime, options) {
                WorkingDirectory = app, UseShellExecute = false, CreateNoWindow = true
            };
            if (check) info.EnvironmentVariables["QT_QPA_PLATFORM"] = "offscreen";
            using (var child = Process.Start(info)) {
                child.WaitForExit();
                if (child.ExitCode != 0 && !check)
                    MessageBox.Show("No s’ha pogut completar la sessió. Comprova que has extret tota la carpeta i que el model és a app\\model.", "MuscleDecode");
                return child.ExitCode;
            }
        } catch (Exception ex) {
            if (!check) MessageBox.Show(ex is ArgumentException ? ex.Message :
                "No es pot iniciar MuscleDecode. Extreu la carpeta sencera abans d’obrir l’aplicació.", "MuscleDecode");
            return 1;
        }
    }
}
