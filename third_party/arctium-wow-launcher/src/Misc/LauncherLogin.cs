// Emberkin (2026-12-17): log the client in from the Emberkin launcher, without the login screen.
//
// With -launcherlogin the client reads WEB_TOKEN and GAME_ACCOUNT from
// HKCU\Software\Blizzard Entertainment\Battle.net\Launch Options\WoW, a key the launcher patches to
// "Custom Game Server Dev" (Patterns.Windows.LauncherLogin). WEB_TOKEN is protected with DPAPI (CryptProtectData,
// current user) and this entropy: the client passes it to CryptUnprotectData (seen in a Wine +crypt trace of
// 1.14.2.42597). The client then sends the text as the cached web credentials of its first logon; the Emberkin
// proxy turns "EK1:ACCOUNT:TOKEN" into a session (LauncherTokenLogin).
//
// --launcher-login <text>: writes the values and adds -launcherlogin to the game's command line. Without it the
// values are removed, so an old token never logs anybody in.

using System.Runtime.InteropServices;
using System.Text;
using Microsoft.Win32;

namespace Arctium.WoW.Launcher.Misc;

[System.Runtime.Versioning.SupportedOSPlatform("windows")]
static class LauncherLogin
{
    // Found by the Emberkin launcher in this program's file: it offers to replace an Arctium without this feature.
    public const string Marker = "EMBERKIN-LAUNCHER-LOGIN-1";

    const string KeyPath = @"Software\Custom Game Server Dev\Battle.net\Launch Options\WoW";
    const string GameAccount = "WoW1";

    static readonly byte[] Entropy = { 0xC8, 0x76, 0xF4, 0xAE, 0x4C, 0x95, 0x2E, 0xFE, 0xF2, 0xFA, 0x0F, 0x54, 0x19, 0xC0, 0x9C, 0x43 };

    /// <summary>Writes WEB_TOKEN and GAME_ACCOUNT for the next client start; false when that failed.</summary>
    public static bool Write(string webToken)
    {
        try
        {
            using var key = Registry.CurrentUser.CreateSubKey(KeyPath);
            key.SetValue("WEB_TOKEN", Protect(Encoding.UTF8.GetBytes(webToken)), RegistryValueKind.Binary);
            key.SetValue("GAME_ACCOUNT", GameAccount, RegistryValueKind.String);

            Console.ForegroundColor = ConsoleColor.Green;
            Console.WriteLine($"Launcher login prepared ({Marker}).");
            Console.ResetColor();
            return true;
        }
        catch (Exception e)
        {
            Console.ForegroundColor = ConsoleColor.Red;
            Console.WriteLine($"Launcher login: {e.Message}");
            Console.ResetColor();
            return false;
        }
    }

    /// <summary>Removes the values (a start without the launcher login).</summary>
    public static void Clear()
    {
        try
        {
            using var key = Registry.CurrentUser.OpenSubKey(KeyPath, true);
            key?.DeleteValue("WEB_TOKEN", false);
            key?.DeleteValue("GAME_ACCOUNT", false);
        }
        catch (Exception)
        {
            // nothing to remove, or no access: the client then has no token to try either way
        }
    }

    static byte[] Protect(byte[] plain)
    {
        var input = new DataBlob { cbData = plain.Length, pbData = Marshal.AllocHGlobal(plain.Length) };
        var entropy = new DataBlob { cbData = Entropy.Length, pbData = Marshal.AllocHGlobal(Entropy.Length) };
        try
        {
            Marshal.Copy(plain, 0, input.pbData, plain.Length);
            Marshal.Copy(Entropy, 0, entropy.pbData, Entropy.Length);

            if (!CryptProtectData(ref input, null, ref entropy, 0, 0, 0, out var output))
                throw new InvalidOperationException($"CryptProtectData failed ({Marshal.GetLastWin32Error()}).");

            var result = new byte[output.cbData];
            Marshal.Copy(output.pbData, result, 0, output.cbData);
            LocalFree(output.pbData);
            return result;
        }
        finally
        {
            Marshal.FreeHGlobal(input.pbData);
            Marshal.FreeHGlobal(entropy.pbData);
        }
    }

    [StructLayout(LayoutKind.Sequential)]
    struct DataBlob
    {
        public int cbData;
        public nint pbData;
    }

    [DllImport("crypt32.dll", SetLastError = true, CharSet = CharSet.Unicode)]
    static extern bool CryptProtectData(ref DataBlob dataIn, string description, ref DataBlob entropy, nint reserved, nint prompt, int flags, out DataBlob dataOut);

    [DllImport("kernel32.dll")]
    static extern nint LocalFree(nint mem);
}
