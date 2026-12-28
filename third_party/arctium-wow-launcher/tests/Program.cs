global using System.Text;
global using Arctium.WoW.Launcher.Constants;
global using Arctium.WoW.Launcher.Misc;
using Arctium.WoW.Launcher;
using Patterns = Arctium.WoW.Launcher.Patterns.Windows;

static void Check(bool success, string message)
{
    if (!success)
        throw new Exception(message);
}

TestNameplates();
TestClientWait();

var root = Directory.CreateTempSubdirectory("Arctium Jörg ").FullName;
try
{
    var files = Path.Combine(root, "files");
    var mappings = Path.Combine(root, "mappings");
    Check(CustomFileMappings.Read(root).Count == 0 && !Directory.Exists(files) && !Directory.Exists(mappings),
        "Missing directories must stay missing");
    var hd = Directory.CreateDirectory(Path.Combine(files, "Böden")).FullName;
    Directory.CreateDirectory(mappings);
    Check(CustomFileMappings.Read(root).Count == 0, "Empty pack");

    var first = Path.Combine(hd, "Éins.blp");
    var second = Path.Combine(files, "two.blp");
    File.WriteAllBytes(first, []);
    File.WriteAllBytes(second, []);
    File.WriteAllBytes(Path.Combine(root, "outside.blp"), []);
    File.WriteAllText(Path.Combine(mappings, "b.txt"), "10;two.blp\n11;two.blp");
    var map = Path.Combine(mappings, "a.txt");
    File.WriteAllLines(map, [
        "", "invalid", "not-a-number;two.blp", "-2;two.blp", "2147483648;two.blp", "7;",
        "10;missing.blp", "10;Böden/Éins.blp", "12;../outside.blp", @"13;Böden\..\..\outside.blp",
        $"14;{second}", "15;Böden", "16;two.blp;extra", "17;two.blp:stream", "18;two.blp\0",
        "24\0;two.blp", "19;link.blp", "20;nested/outside.blp", "21;two.blp", "22;two.blp"
    ], Encoding.UTF8);
    using (var stream = File.Open(map, FileMode.Append))
        stream.Write([0xff, 0x0a, .. "23;Böden\\Éins.blp"u8]);
    if (!OperatingSystem.IsWindows()) // Windows may require elevation for symlinks.
    {
        File.CreateSymbolicLink(Path.Combine(files, "link.blp"), Path.Combine(root, "outside.blp"));
        Directory.CreateSymbolicLink(Path.Combine(files, "nested"), root);
    }

    var entries = CustomFileMappings.Read(root);
    Check(entries.Count == 5 && entries[10] == first && entries[11] == second && entries[23] == first,
        "Expected only valid rows, first valid ID wins, both path separators work");
    var address = (nint)0x1234 << 32;
    var buffer = CustomFileMappings.Encode(entries, address, CustomFileMappings.Size(entries));
    var offset = entries.Count * 12;
    for (var i = 0; i < entries.Count; i++)
    {
        var path = entries[BitConverter.ToInt32(buffer, i * 12)];
        Check(BitConverter.ToInt64(buffer, i * 12 + 4) == address + offset, "Pointer not at string start");
        var end = Array.IndexOf(buffer, (byte)0, offset);
        Check(Encoding.UTF8.GetString(buffer, offset, end - offset) == path, "UTF-8 path or terminator");
        offset = end + 1;
    }
    Check(buffer.Length == offset, "Wrong table size");

    // A shared string exercises the byte limit without allocating gigabytes.
    var longPath = new string('a', 32768);
    var oversized = Enumerable.Range(1, 65536).ToDictionary(id => id, _ => longPath);
    Check(ModLoader.Prepare([], address, 0, [], false) == null, "Empty pack");
    try
    {
        CustomFileMappings.Size(oversized);
        throw new Exception("Oversized table accepted");
    }
    catch (OverflowException) { }

    // Mock image only. A missing pattern or a short write must leave all three sites intact.
    foreach (var alternate in new[] { false, true })
    {
        var image = new byte[256];
        var sites = new[] { alternate ? Patterns.LoadByFileIdAlternate : Patterns.LoadByFileId,
            alternate ? Patterns.LoadByFilePathAlternate : Patterns.LoadByFilePath, Patterns.CustomFileIdHook };
        for (var i = 0; i < sites.Length; i++)
            sites[i].Select(value => (byte)value).ToArray().CopyTo(image, 64 * (i + 1));

        foreach (var missing in new[] { 64, 128, 192 })
        {
            var incomplete = image.ToArray();
            incomplete[missing] = 0;
            Check(ModLoader.Prepare(incomplete, address, 0, entries, alternate) == null && NativeWindows.Allocations == 0,
                "Missing pattern must disable all custom patches before allocation");
        }

        NativeWindows.ShortWrite = true;
        Check(ModLoader.Prepare(image, address, 0, entries, alternate) == null && NativeWindows.Allocations == 0,
            "Short write must release both blocks");
        NativeWindows.ShortWrite = false;
        var apply = ModLoader.Prepare(image, address, 0, entries, alternate);
        var changed = image.ToArray();
        changed[192]++;
        var before = changed.ToArray();
        apply(changed);
        Check(changed.SequenceEqual(before) && NativeWindows.Allocations == 0, "Changed hook must skip the whole group");

        ModLoader.Prepare(image, address, 0, entries, alternate)(image);
        Check(BitConverter.ToInt32(image, alternate ? 67 : 70) == 0 && BitConverter.ToInt32(image, 131) == 0 &&
            image[193] == 0xb8 && NativeWindows.Allocations == 2, "All three sites must change together");
        NativeWindows.Allocations = 0;
    }
    Console.WriteLine("Custom file tests passed.");
}
finally
{
    Directory.Delete(root, true);
}

static void TestNameplates()
{
    static byte[] Client(params byte[] registers)
    {
        var data = new byte[4096];
        BitConverter.GetBytes(41f).CopyTo(data, 3000);
        BitConverter.GetBytes(20f).CopyTo(data, 3004);
        for (var i = 0; i < registers.Length; i++)
        {
            var at = 100 + i * 200;
            byte[] code = [0x84, 0xC0, 0x74, 0x0A, 0xF3, 0x0F, 0x10, registers[i], 0, 0, 0, 0, 0xEB, 0x08, 0xF3, 0x0F, 0x10, registers[i], 0, 0, 0, 0, 0xCC];
            BitConverter.GetBytes(3000 - (at + 12)).CopyTo(code, 8);
            BitConverter.GetBytes(3004 - (at + 22)).CopyTo(code, 18);
            code.CopyTo(data, at);
        }
        return data;
    }

    var client = Client(0x0D, 0x05, 0x0D);
    var found = NameplateDistance.Find(client);
    Check(found.Select(f => f.Offset).SequenceEqual([102L, 302L, 502L]), "The three places");
    foreach (var (offset, patch) in found)
        patch.CopyTo(client, offset);
    for (var i = 0; i < 3; i++)
    {
        var at = 100 + i * 200;
        Check(client[at + 2] == 0xB8 && BitConverter.ToSingle(client, at + 3) == NameplateDistance.Limit, "The limit");
        Check(client[at + 10] == (i == 1 ? 0xC0 : 0xC8), "The register of the old code");
        Check(client[at + 11] == 0xEB && at + 13 + client[at + 12] == at + 22 && client[at + 22] == 0xCC, "Goes on behind the old code");
    }
    Check(NameplateDistance.Find(client).Count == 0, "Not twice");
    Check(NameplateDistance.Find(Client(0x0D, 0x05)).Count == 0, "Two places are not this client");
    Check(NameplateDistance.Find(Client(0x0D, 0x05, 0x0D, 0x0D)).Count == 0, "Four places are not this client");
    Check(NameplateDistance.Find(Client(0x0D, 0x05, 0x15)).Count == 0, "Another register");
    Check(NameplateDistance.Find(Client(0x0D, 0x05, 0x0D, 0x15)).Count == 0, "Three places and one like them");
    var more = Client(0x0D, 0x05, 0x0D, 0x0D);
    BitConverter.GetBytes(3008 - (700 + 22)).CopyTo(more, 700 + 18);
    Check(NameplateDistance.Find(more).Count == 3, "The same code with another number is something else");
    var other = Client(0x0D, 0x05, 0x0D);
    BitConverter.GetBytes(25f).CopyTo(other, 3004);
    Check(NameplateDistance.Find(other).Count == 0, "Other values");
    BitConverter.GetBytes(int.MaxValue).CopyTo(other, 108);
    BitConverter.GetBytes(int.MinValue).CopyTo(other, 118);
    Check(NameplateDistance.Find(other).Count == 0, "A target outside the client");
    Check(NameplateDistance.Find([]).Count == 0, "Nothing at all");
    if (Environment.GetEnvironmentVariable("CLIENT_DUMP") is { Length: > 0 } dump)
        Check(NameplateDistance.Find(File.ReadAllBytes(dump)).Select(f => f.Offset).SequenceEqual([0x1626010L, 0x16272F7L, 0x1627377L]),
            "The real client (a copy of its unpacked code)");
    Console.WriteLine("Nameplate tests passed.");
}

static void TestClientWait()
{
    Check(ClientWait.PauseFor("VirtualApple @ 2.50GHz") > 0, "A pause under Rosetta");
    foreach (var brand in new[] { "", "Intel(R) Core(TM) i7-8700K CPU @ 3.70GHz", "AMD Ryzen 7 5800X 8-Core Processor", "Apple M1", "QEMU Virtual CPU" })
        Check(ClientWait.PauseFor(brand) == 0, $"No pause on {brand}");

    // The answers of the client one after another; a question about its end only after "no answer" (0).
    (bool Result, int Questions, int Ends, int Sleeps) Run(int pause, bool ended, params long[] answers)
    {
        int questions = 0, ends = 0, sleeps = 0;
        var result = ClientWait.ForImage(() => answers[questions++], () => { ends++; return ended; }, pause,
            ms => { Check(ms == pause, "The length of the pause"); sleeps++; });
        return (result, questions, ends, sleeps);
    }

    Check(Run(0, false, 0x1000, 0x1000, 0x3663000, 0x1000) == (true, 3, 0, 0), "Windows: only questions, no pause, stops at once");
    Check(Run(10, false, 0x1000, 0x1000, 0x3663000, 0x1000) == (true, 3, 0, 2), "Rosetta: a pause between two questions, none at the end");
    Check(Run(0, false, 0x1001) == (true, 1, 0, 0), "Ready at the first question");
    Check(Run(0, false, 0, 0x1000, 0x2000) == (true, 3, 1, 0), "No answer yet, but the client runs");
    Check(Run(0, true, 0x1000, 0) == (false, 2, 1, 0), "The client ended");
    Check(ClientWait.StartAgain(1, 10) && ClientWait.StartAgain(4, 10) && !ClientWait.StartAgain(5, 10), "Rosetta: five starts at most");
    Check(!ClientWait.StartAgain(1, 0), "Windows: no second start");
    Check(ClientWait.TooLate(MemType.Mapped, 10) && !ClientWait.TooLate(MemType.Image, 10), "Rosetta: the moment missed");
    Check(!ClientWait.TooLate(MemType.Mapped, 0), "Windows: goes on as before");
    Console.WriteLine("Client wait tests passed.");
}

static class NativeWindows
{
    public static bool ShortWrite;
    public static int Allocations;

    public static nint VirtualAllocEx(nint process, nint address, uint length, uint flags, uint protection)
        => ++Allocations;

    public static bool WriteProcessMemory(nint process, nint address, byte[] data, int length, out nuint written)
    {
        written = (nuint)(ShortWrite && address == 2 ? length - 1 : length);
        return true;
    }

    public static bool VirtualProtectEx(nint process, nint address, uint length, uint protection, out uint old)
    {
        old = (uint)MemProtection.ReadWrite;
        return protection == (uint)(address == 1 ? MemProtection.ReadOnly : MemProtection.ExecuteRead);
    }

    public static bool FlushInstructionCache(nint process, nint address, uint length) => address == 2;

    public static bool VirtualFreeEx(nint process, nint address, nuint length, uint flags)
    {
        Allocations--;
        return true;
    }
}
