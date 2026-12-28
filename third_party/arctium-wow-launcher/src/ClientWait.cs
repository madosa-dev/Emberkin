// Emberkin (2026-12-28): how the launcher waits for the client's unpacker (EMBERKIN.md, change 9).

using System.Runtime.Intrinsics.X86;

namespace Arctium.WoW.Launcher;

/// <summary>
/// The unpacker makes the whole image one writable region, copies it and maps the copy read-only. The launcher has to
/// stop the client between the first and the last of these: 47 ms on an M1 Mac, unknown and probably less on a PC. So it
/// asks for the region without a pause, on Windows as under Proton.
/// Under Rosetta 2 (Wine on an Apple silicon Mac) this ends the client: Wine answers VirtualQueryEx for another process in
/// that process, by a signal to its thread, and now and then one hits the unpacker where it does not survive it (2 of 6
/// starts with a question every millisecond, 600 questions). A pause of 10 ms asks 60 times and still meets the 47 ms;
/// a start that fails all the same is done again.
/// </summary>
static class ClientWait
{
    const int RosettaPause = 10;
    const int Attempts = 5;

    /// <summary>Milliseconds between two questions; 0 on every real x64 processor.</summary>
    public static readonly int Pause = PauseFor(ProcessorBrand());

    /// <summary>Even with the pause about one start in 10 fails under Rosetta. Elsewhere it has another reason and stays.</summary>
    public static bool StartAgain(int attempt) => StartAgain(attempt, Pause);

    public static bool StartAgain(int attempt, int pause) => pause > 0 && attempt < Attempts;

    /// <summary>With a pause the launcher can miss the moment (a faster Mac): the read-only copy takes no patches any more.</summary>
    public static bool TooLate(MemType type) => TooLate(type, Pause);

    public static bool TooLate(MemType type, int pause) => pause > 0 && type == MemType.Mapped;

    public static int PauseFor(string brand) => brand.StartsWith("VirtualApple", StringComparison.Ordinal) ? RosettaPause : 0;

    /// <summary>Asks until the image is one region. False: the client ended meanwhile.</summary>
    /// <param name="regionSize">The size of the region at the image base, 0 if the client gives no answer.</param>
    public static bool ForImage(Func<long> regionSize, Func<bool> ended, int pause, Action<int> sleep)
    {
        long size;

        while ((size = regionSize()) <= 0x1000)
        {
            // Without this check a client that ended kept the launcher busy forever.
            if (size == 0 && ended())
                return false;

            if (pause > 0)
                sleep(pause);
        }

        return true;
    }

    static string ProcessorBrand()
    {
        if (!X86Base.IsSupported || (uint)X86Base.CpuId(unchecked((int)0x80000000), 0).Eax < 0x80000004)
            return "";

        var brand = new byte[48];

        for (var i = 0; i < 3; i++)
        {
            var (a, b, c, d) = X86Base.CpuId(unchecked((int)0x80000002) + i, 0);

            BitConverter.GetBytes(a).CopyTo(brand, i * 16);
            BitConverter.GetBytes(b).CopyTo(brand, i * 16 + 4);
            BitConverter.GetBytes(c).CopyTo(brand, i * 16 + 8);
            BitConverter.GetBytes(d).CopyTo(brand, i * 16 + 12);
        }

        return Encoding.ASCII.GetString(brand).Trim('\0', ' ');
    }
}
