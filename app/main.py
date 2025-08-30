import sys
import os
import zlib

def main():
    # You can use print statements as follows for debugging, they'll be visible when running tests.
    print("Logs from your program will appear here!", file=sys.stderr)

    # Uncomment this block to pass the first stage
    
    command = sys.argv[1]
    if command == "init":
        os.mkdir(".git")
        os.mkdir(".git/objects")
        os.mkdir(".git/refs")
        with open(".git/HEAD", "w") as f:
            f.write("ref: refs/heads/main\n")
        print("Initialized git directory")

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

    else:
        raise RuntimeError(f"Unknown command #{command}")


if __name__ == "__main__":
    main()
