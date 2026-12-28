import Foundation

// Extract into a fresh private directory. Never ask an archive to write to
// disk itself. In particular do not restore ACLs, owners, flags or xattrs.
struct Archive {
    static func components(_ name: String) throws -> [String] {
        let parts = name.components(separatedBy: "/")
        guard name.utf8.count <= 1024, parts.count <= 64,
              !name.contains("\\"), !name.contains(":"),
              !name.unicodeScalars.contains(where: CharacterSet.controlCharacters.contains),
              parts.allSatisfy({ !$0.isEmpty && $0 != ".." && $0 != "." }) else { throw Failure.archive }
        return parts
    }

    static func extract(_ source: URL, to root: URL) throws {
        guard let reader = archive_read_new() else { throw Failure.archive }
        defer { archive_read_free(reader) }
        guard archive_read_support_filter_gzip(reader) == 0,
              archive_read_support_format_tar(reader) == 0,
              archive_read_open_filename(reader, source.path, 65536) == 0,
              mkdir(root.path, 0o700) == 0 else { throw Failure.archive }

        var links = [(String, String, String)]()
        var files = Set<String>(), seen = Set<String>()
        var buffer = [UInt8](repeating: 0, count: 65536)
        var budget: Int64 = 1 << 30
        var item: OpaquePointer?
        while true {
            let code = archive_read_next_header(reader, &item)
            if code == 1 { break } // ARCHIVE_EOF
            guard code == 0, let entry = item, archive_entry_hardlink(entry) == nil,
                  let ptr = archive_entry_pathname(entry), var name = String(validatingUTF8: ptr)
            else { throw Failure.archive }
            let mode = archive_entry_mode(entry), kind = mode & S_IFMT
            if kind == S_IFDIR && name.hasSuffix("/") { name.removeLast() }
            let parts = try components(name)
            guard seen.count < 60000, seen.insert(name.lowercased()).inserted,
                  mode & 0o7000 == 0 else { throw Failure.archive }
            var path = root.path
            for part in parts.dropLast() {
                path += "/" + part
                if mkdir(path, 0o700) != 0 && errno != EEXIST { throw Failure.archive }
            }
            path += "/" + parts.last!
            switch kind {
            case S_IFDIR:
                if mkdir(path, 0o700) != 0 && errno != EEXIST { throw Failure.archive }
                var info = stat()
                guard lstat(path, &info) == 0, info.st_mode & S_IFMT == S_IFDIR else { throw Failure.archive }
            case S_IFREG:
                let size = archive_entry_size(entry)
                guard size >= 0, size <= budget, mode & 0o022 == 0 else { throw Failure.archive }
                budget -= size
                let fd = open(path, O_WRONLY | O_CREAT | O_EXCL | O_NOFOLLOW, mode & 0o100 == 0 ? 0o600 : 0o700)
                guard fd >= 0 else { throw Failure.archive }
                let handle = FileHandle(fileDescriptor: fd, closeOnDealloc: true)
                var remaining = size
                while remaining > 0 {
                    let count = buffer.withUnsafeMutableBytes { archive_read_data(reader, $0.baseAddress, $0.count) }
                    guard count > 0, count <= remaining else { throw Failure.archive }
                    try handle.write(contentsOf: Data(buffer[0..<count]))
                    remaining -= Int64(count)
                }
                try handle.close()
                files.insert(name)
            case S_IFLNK:
                guard let raw = archive_entry_symlink(entry), let target = String(validatingUTF8: raw),
                      !target.hasPrefix("/") else { throw Failure.archive }
                var resolved = Array(parts.dropLast())
                for part in target.components(separatedBy: "/") {
                    if part == ".." {
                        guard !resolved.isEmpty else { throw Failure.archive }
                        resolved.removeLast()
                    } else {
                        resolved += try components(part)
                    }
                }
                links.append((path, target, resolved.joined(separator: "/")))
            default: throw Failure.archive
            }
        }
        // Only direct links to ordinary files in this archive. No link can
        // ever act as a parent of another entry, even on case-folding APFS.
        for (path, target, resolved) in links {
            guard files.contains(resolved), symlink(target, path) == 0 else { throw Failure.archive }
        }
    }
}
