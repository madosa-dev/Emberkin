// Emberkin (2026-12-27): lets nameplateMaxDistance go beyond 20 yards (EMBERKIN.md, change 8).

using System.Buffers.Binary;

namespace Arctium.WoW.Launcher;

/// <summary>
/// The client allows 41 yards for expansions and 20 for classic. It picks the value in three places: once when the setting
/// is written and twice when it is read. Each of them is replaced by one limit; the setting itself keeps its default.
/// </summary>
static class NameplateDistance
{
    public const float Limit = 100;

    const int Sites = 3;
    const int Expansion = 4, Classic = 14;      // the two "movss xmm, [rip+x]" inside the pattern

    /// <summary>The offsets and the code to write there, or nothing if this client does not look exactly as expected.</summary>
    public static List<(long Offset, byte[] Patch)> Find(byte[] data)
    {
        var found = new List<(long, byte[])>();

        foreach (var site in data.FindPattern(Patterns.Windows.NameplateDistance, int.MaxValue, data.Length))
        {
            // The same code with other numbers is something else.
            if (Constant(data, site + Expansion) != 41 || Constant(data, site + Classic) != 20)
                continue;

            var register = data[site + Expansion + 3];

            if (register is not (0x05 or 0x0D) || data[site + Classic + 3] != register)
                return [];

            // mov eax, limit; movd xmm, eax; jmp to the end of the old code
            byte[] patch = [0xB8, 0, 0, 0, 0, 0x66, 0x0F, 0x6E, (byte)(register == 0x05 ? 0xC0 : 0xC8), 0xEB, 0x09,
                0x90, 0x90, 0x90, 0x90, 0x90, 0x90, 0x90, 0x90, 0x90];
            BinaryPrimitives.WriteSingleLittleEndian(patch.AsSpan(1), Limit);
            found.Add((site + 2, patch));
        }

        return found.Count == Sites ? found : [];
    }

    static float Constant(byte[] data, long instruction)
    {
        var target = instruction + 8 + BitConverter.ToInt32(data, (int)instruction + 4);

        return target >= 0 && target <= data.Length - 4 ? BitConverter.ToSingle(data, (int)target) : 0;
    }
}
