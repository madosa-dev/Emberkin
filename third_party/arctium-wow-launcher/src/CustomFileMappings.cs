// Emberkin: validate the optional pack before starting the client. A bad row must
// neither discard its neighbours nor let the client open files outside the pack.
using System.Globalization;
using System.Text;

namespace Arctium.WoW.Launcher;

static class CustomFileMappings
{
    public static Dictionary<int, string> Read(string directory)
    {
        var entries = new Dictionary<int, string>();
        try
        {
            var root = Path.GetFullPath(directory);
            var files = Path.Combine(root, "files");
            var mappings = Path.Combine(root, "mappings");
            CheckDirectory(files);
            CheckDirectory(mappings);

            // The first valid occurrence of an ID wins, independent of directory order.
            foreach (var file in Directory.GetFiles(mappings, "*.txt").Order(StringComparer.Ordinal))
            {
                try
                {
                    ReadFile(file, files, entries);
                }
                catch (Exception ex) when (IsInputError(ex))
                {
                    Console.WriteLine($"Skipping mapping file '{file}': {ex.Message}");
                }
            }
        }
        catch (Exception ex) when (IsInputError(ex))
        {
            Console.WriteLine($"Cannot read custom files: {ex.Message}");
        }

        if (entries.Count == 0)
            Console.WriteLine("No usable custom file mappings. Starting without custom files.");

        return entries;
    }

    static void ReadFile(string file, string files, Dictionary<int, string> entries)
    {
        RejectLink(file);
        var number = 0;
        foreach (var row in File.ReadLines(file, Encoding.UTF8))
        {
            number++;
            if (string.IsNullOrWhiteSpace(row))
                continue;

            try
            {
                var fields = row.Split(';', 3, StringSplitOptions.TrimEntries);
                // The original lookup passes negative IDs (high bit set) to the client.
                if (fields.Length != 2 || row.Contains('\uFFFD') || row.Contains('\0') ||
                    !int.TryParse(fields[0], NumberStyles.None, CultureInfo.InvariantCulture, out var id))
                    throw new InvalidDataException("Expected fileId;relative/path in UTF-8.");

                var path = Resolve(files, fields[1]);
                if (!entries.TryAdd(id, path))
                    throw new InvalidDataException($"Duplicate file ID {id}.");
            }
            catch (Exception ex) when (IsInputError(ex))
            {
                Console.WriteLine($"Skipping {Path.GetFileName(file)}:{number}: {ex.Message}");
            }
        }
    }

    static bool IsInputError(Exception ex) =>
        ex is IOException or InvalidDataException or UnauthorizedAccessException or ArgumentException or NotSupportedException;

    static void CheckDirectory(string path)
    {
        if (!Directory.Exists(path))
            throw new DirectoryNotFoundException($"Missing or inaccessible folder '{path}'.");

        RejectLink(path);
    }

    static void RejectLink(string path)
    {
        if ((File.GetAttributes(path) & FileAttributes.ReparsePoint) != 0)
            throw new InvalidDataException($"Links are not supported: '{path}'.");
    }

    static string Resolve(string files, string relative)
    {
        // Check every component, including junctions. Reject drive paths, streams
        // and trailing dots/spaces that Windows could normalize to another name.
        var path = files;
        foreach (var part in relative.Split('/', '\\'))
        {
            if (part.Length == 0 || part.EndsWith('.') || part.EndsWith(' ') ||
                part.Contains(':') || part.IndexOfAny(Path.GetInvalidFileNameChars()) >= 0)
                throw new InvalidDataException($"Invalid relative path '{relative}'.");

            path = Path.Combine(path, part);
            RejectLink(path);
        }

        if (!File.Exists(path))
            throw new FileNotFoundException($"Not a file: '{path}'.");

        // MAX_PATH: how the client treats a longer one is unknown.
        if (Encoding.UTF8.GetByteCount(path) > 259)
            throw new InvalidDataException($"Path too long: '{path}'.");

        return path;
    }

    // One contiguous block: packed (int32 ID, int64 pointer) records, then UTF-8
    // strings. Count bytes rather than characters, including the terminating NUL.
    const int RecordSize = sizeof(int) + sizeof(long);

    public static int Size(Dictionary<int, string> entries)
    {
        var size = checked(entries.Count * RecordSize);
        foreach (var path in entries.Values)
            size = checked(size + Encoding.UTF8.GetByteCount(path) + 1);

        return size;
    }

    public static byte[] Encode(Dictionary<int, string> entries, nint address, int size)
    {
        var data = new byte[size];
        var record = 0;
        var pos = checked(entries.Count * RecordSize);
        foreach (var (id, path) in entries)
        {
            BitConverter.TryWriteBytes(data.AsSpan(record), id);
            BitConverter.TryWriteBytes(data.AsSpan(record + sizeof(int)), checked((long)address + pos));
            record += RecordSize;
            pos += Encoding.UTF8.GetBytes(path, data.AsSpan(pos));
            data[pos++] = 0;
        }

        return data;
    }
}
