import sys
import os
import zlib
import hashlib

def main():
    # You can use print statements as follows for debugging, they'll be visible when running tests.
    print("Logs from your program will appear here!", file=sys.stderr)

    # Uncomment this block to pass the first stage
    
    command = sys.argv[1]
    if command == "init":
        if not os.path.exists(".git"):
            os.mkdir(".git")
            os.mkdir(".git/objects")
            os.mkdir(".git/refs")
            with open(".git/HEAD", "w") as f:
                f.write("ref: refs/heads/main\n")
            print("Initialized git directory")
        else:
            print(".git directory already exists")

    elif command == "cat-file":
        if len(sys.argv) != 4 or sys.argv[2] != "-p":
            raise RuntimeError("Usage: cat-file -p <sha>")

        sha1 = sys.argv[3]
        object_path = os.path.join(".git", "objects", sha1[:2], sha1[2:])

        with open(object_path, "rb") as f:
            compressed_data = f.read()

        decompressed_data = zlib.decompress(compressed_data)

        # Find where header ends and content starts
        null_index = decompressed_data.index(b'\x00')
        content = decompressed_data[null_index + 1:]

        # Output the content (raw)
        sys.stdout.buffer.write(content)

    elif command == "hash-object":
        if len(sys.argv) < 3:
            raise RuntimeError("Usage: hash-object [-w] <file>")

        write = False
        file_arg_index = 2
        if sys.argv[2] == "-w":
            write = True
            if len(sys.argv) < 4:
                raise RuntimeError("Usage: hash-object [-w] <file>")
            file_arg_index = 3

        filepath = sys.argv[file_arg_index]
        with open(filepath, "rb") as f:
            content = f.read()

        # Create blob header: "blob <size>\0"
        header = f"blob {len(content)}\0".encode()
        store = header + content

        # Compute SHA-1 hash
        sha1 = hashlib.sha1(store).hexdigest()
        print(sha1)

        if write:
            # Store in .git/objects/<sha1[:2]>/<sha1[2:]>
            dir_path = os.path.join(".git", "objects", sha1[:2])
            file_path = os.path.join(dir_path, sha1[2:])
            os.makedirs(dir_path, exist_ok=True)

            compressed = zlib.compress(store)
            with open(file_path, "wb") as f:
                f.write(compressed)

    else:
        raise RuntimeError(f"Unknown command #{command}")


if __name__ == "__main__":
    main()
