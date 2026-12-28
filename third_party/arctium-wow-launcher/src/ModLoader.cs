// Copyright (c) Arctium.
// Licensed under the MIT license. See LICENSE file in the project root for full license information.

namespace Arctium.WoW.Launcher;

static class ModLoader
{
    const string Marker = "EMBERKIN-CUSTOM-FILES-1";
    const int HookSize = 13;

    // QueuePatch(pattern) cancels the entire launch on a miss. Resolve the available
    // sites first and only publish them together in the final remap buffer.
    public static Action<byte[]> Prepare(byte[] image, nint baseAddress, nint process,
        Dictionary<int, string> entries, bool alternate)
    {
        if (entries.Count == 0)
            return null;

        var byId = (int)image.FindPattern(alternate ? Patterns.Windows.LoadByFileIdAlternate : Patterns.Windows.LoadByFileId);
        var byPath = (int)image.FindPattern(alternate ? Patterns.Windows.LoadByFilePathAlternate : Patterns.Windows.LoadByFilePath);
        var hook = (int)image.FindPattern(Patterns.Windows.CustomFileIdHook);
        if (byId == 0 || byPath == 0 || hook == 0)
        {
            var missing = byId == 0 ? "LoadByFileId" : byPath == 0 ? "LoadByFilePath" : "CustomFileIdHook";
            Console.WriteLine($"No {missing} pattern. Starting without custom files.");
            return null;
        }

        // The first match is the one known to work; more than one is worth knowing when a client misbehaves.
        foreach (var (name, pattern, first) in new[]
        {
            ("LoadByFileId", alternate ? Patterns.Windows.LoadByFileIdAlternate : Patterns.Windows.LoadByFileId, byId),
            ("LoadByFilePath", alternate ? Patterns.Windows.LoadByFilePathAlternate : Patterns.Windows.LoadByFilePath, byPath),
            ("CustomFileIdHook", Patterns.Windows.CustomFileIdHook, hook)
        })
        {
            if (image.FindPattern(pattern, first + 1L, 0L) != 0)
                Console.WriteLine($"{name} matches more than once. Using the first.");
        }

        var whole = alternate ? 0 : FindWholeFile(image, byId, byPath, hook);
        var originalWhole = whole == 0 ? null : image.AsSpan(whole, Patterns.Windows.ReadWholeByFileId.Length).ToArray();

        byId += alternate ? 3 : 6;
        byPath += 3;
        var originalId = image.AsSpan(byId, Patches.Windows.NoJump.Length).ToArray();
        var originalPath = image.AsSpan(byPath, Patches.Windows.NoJump.Length).ToArray();
        var originalHook = image.AsSpan(hook, HookSize).ToArray();

        nint table = 0, code = 0;
        try
        {
            var size = CustomFileMappings.Size(entries);
            table = Allocate(process, size);
            WriteBlock(process, table, CustomFileMappings.Encode(entries, table, size), MemProtection.ReadOnly);

            var trampoline = BuildTrampoline(table, entries.Count, originalHook, baseAddress + hook + HookSize);
            code = Allocate(process, trampoline.Length);
            WriteBlock(process, code, trampoline, MemProtection.ExecuteRead);
            var jump = Jump(code);

            return data =>
            {
                // The client ran between snapshots. Never write into a changed
                // site or split these patches across different memory regions.
                if (!Unchanged(data, byId, originalId) || !Unchanged(data, byPath, originalPath) ||
                    !Unchanged(data, hook, originalHook) || (whole != 0 && !Unchanged(data, whole, originalWhole)))
                {
                    Release(process, table, code);
                    Console.WriteLine("Client code changed. Starting without custom files.");
                    return;
                }

                Patches.Windows.NoJump.CopyTo(data, byId);
                Patches.Windows.NoJump.CopyTo(data, byPath);
                if (whole != 0)
                    data[whole + 5] = 0; // JE rel8 -> JE +0. NoJump is for rel32 and would overwrite the table load.
                jump.CopyTo(data, hook);
                Console.WriteLine($"Loaded {entries.Count} custom file mappings ({Marker}).");
            };
        }
        catch (Exception ex) when (ex is IOException or OverflowException or OutOfMemoryException)
        {
            Release(process, table, code);
            Console.WriteLine($"Starting without custom files: {ex.Message}");
            return null;
        }
    }

    // RestartGx reads textures through another CAS.cpp entry point. Its bit-0 test skips
    // the same loose file lookup. A miss there still tries the name hash, then CASC.
    // Other builds may only have the original three sites. Keep those working.
    static int FindWholeFile(byte[] image, int byId, int byPath, int hook)
    {
        long Target(int displacement) => displacement + 4L + BitConverter.ToInt32(image, displacement);

        var pattern = Patterns.Windows.ReadWholeByFileId;
        var whole = (int)image.FindPattern(pattern);
        if (whole != 0 && image.FindPattern(pattern, whole + 1L, 0L) == 0 &&
            Target(whole + 17) == hook && // call rel32
            image[byId + 12] == 0x0D && image[byPath + 9] == 0x0D && // mov rcx,[rip+disp32]
            Target(whole + 9) == Target(byId + 13) && Target(whole + 9) == Target(byPath + 10))
            return whole;

        Console.WriteLine("No unique ReadWholeByFileId pattern for this lookup. Custom files may not survive graphics changes.");
        return 0;
    }

    static bool Unchanged(byte[] data, int offset, byte[] original) =>
        offset <= data.Length - original.Length && data.AsSpan(offset, original.Length).SequenceEqual(original);

    static nint Allocate(nint process, int size)
    {
        var address = NativeWindows.VirtualAllocEx(process, 0, (uint)size,
            (uint)(MemState.Reserve | MemState.Commit), (uint)MemProtection.ReadWrite);
        if (address == 0)
            throw new IOException("Cannot allocate custom file memory.");

        return address;
    }

    static void WriteBlock(nint process, nint address, byte[] data, MemProtection protection)
    {
        var length = (uint)data.Length;
        if (!NativeWindows.WriteProcessMemory(process, address, data, data.Length, out var written) || written != length ||
            !NativeWindows.VirtualProtectEx(process, address, length, (uint)protection, out _) ||
            (protection == MemProtection.ExecuteRead && !NativeWindows.FlushInstructionCache(process, address, length)))
            throw new IOException("Cannot write or protect custom file memory.");
    }

    static void Release(nint process, nint table, nint code)
    {
        const uint memRelease = 0x8000;
        if (code != 0)
            NativeWindows.VirtualFreeEx(process, code, 0, memRelease);
        if (table != 0)
            NativeWindows.VirtualFreeEx(process, table, 0, memRelease);
    }

    static byte[] Jump(nint destination)
    {
        var jump = new byte[] { 0x48, 0xB8, 0, 0, 0, 0, 0, 0, 0, 0, 0xFF, 0xE0, 0x90 };
        BitConverter.TryWriteBytes(jump.AsSpan(2), (long)destination);
        return jump;
    }

    static byte[] BuildTrampoline(nint table, int count, byte[] original, nint continuation)
    {
        // Keep Arctium's linear lookup: 320 packed records occupy just 3840
        // contiguous bytes. Negative IDs branch to the original instructions.
        var asm = new byte[]
        {
            0x85, 0xD2, 0x0F, 0x88, 0x72, 0xAF, 0xFF, 0xFF, 0x33, 0xC0,
            0x49, 0xB9, 0x22, 0x22, 0x22, 0x22, 0x11, 0x11, 0x11, 0x11,
            0x8D, 0x0C, 0x40, 0xC1, 0xE1, 0x02, 0x42, 0x39, 0x14, 0x09,
            0x74, 0x0C, 0xFF, 0xC0, 0x3D, 0xEF, 0xBE, 0xAD, 0xDE, 0x72,
            0xEB, 0x33, 0xC0, 0xC3, 0x4A, 0x8B, 0x44, 0x09, 0x04, 0xC3
        };

        BitConverter.TryWriteBytes(asm.AsSpan(4), asm.Length - 8);
        BitConverter.TryWriteBytes(asm.AsSpan(12), (long)table);
        BitConverter.TryWriteBytes(asm.AsSpan(35), count);
        return [.. asm, .. original, .. Jump(continuation)];
    }
}
