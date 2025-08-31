import sys
import os
import zlib
import hashlib
import time
import requests

def fetch_refs(repo_url):
    if repo_url.endswith("/"):
        repo_url = repo_url[:-1]
    refs_url = f"{repo_url}/info/refs?service=git-upload-pack"

    response = requests.get(refs_url)
    if response.status_code != 200:
        raise RuntimeError(f"Failed to fetch refs: {response.status_code}")

    lines = response.content.split(b"\n")
    refs = {}
    for raw in lines:
        if not raw or raw.startswith(b"#") or raw.startswith(b"0000"):
            continue
        # strip length prefix if present
        if len(raw) > 4 and all(chr(c) in "0123456789abcdef" for c in raw[:4].lower()):
            raw = raw[4:]
        if b"\x00" in raw:
            raw = raw.split(b"\x00", 1)[0]
        parts = raw.strip().split()
        if len(parts) == 2:
            sha, ref = parts
            refs[ref.decode()] = sha.decode()

    return refs


def fetch_pack(repo_url, commit_sha, target_dir):
    """Fetch the packfile and save it directly into .git/objects/pack/"""
    if repo_url.endswith("/"):
        repo_url = repo_url[:-1]
    pack_url = f"{repo_url}/git-upload-pack"

    # request: pkt-line with "want" and "done"
    want_line = f"want {commit_sha}\n".encode()
    pkt = f"{len(want_line)+4:04x}".encode() + want_line
    pkt += b"0000"  # flush
    pkt += b"0009done\n"  # end of request

    headers = {"Content-Type": "application/x-git-upload-pack-request"}
    response = requests.post(pack_url, data=pkt, headers=headers)
    if response.status_code != 200:
        raise RuntimeError(f"Failed to fetch packfile: {response.status_code}")

    data = response.content

    # locate PACK header
    idx = data.find(b"PACK")
    if idx == -1:
        raise RuntimeError("No PACK data found")
    pack_data = data[idx:]

    # save into .git/objects/pack/
    pack_dir = os.path.join(target_dir, ".git", "objects", "pack")
    os.makedirs(pack_dir, exist_ok=True)
    with open(os.path.join(pack_dir, "pack.pack"), "wb") as f:
        f.write(pack_data)

    print("Saved packfile to .git/objects/pack/pack.pack")


def clone_init(target_dir):
    git_dir = os.path.join(target_dir, ".git")
    os.makedirs(os.path.join(git_dir, "objects"), exist_ok=True)
    os.makedirs(os.path.join(git_dir, "refs", "heads"), exist_ok=True)
    with open(os.path.join(git_dir, "HEAD"), "w") as f:
        f.write("ref: refs/heads/main\n")

def write_object(obj_type, content):
    header = f"{obj_type} {len(content)}\0".encode()
    store = header + content
    sha1 = hashlib.sha1(store).hexdigest()
    path = f".git/objects/{sha1[:2]}/{sha1[2:]}"
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if not os.path.exists(path):
        with open(path, "wb") as f:
            f.write(zlib.compress(store))
    return sha1

def write_blob(path):
    with open(path, "rb") as f:
        data = f.read()
    return write_object("blob", data)

def write_tree(dir_path="."):
    entries = []
    for name in sorted(os.listdir(dir_path)):
        if name == ".git":
            continue
        full_path = os.path.join(dir_path, name)
        if os.path.isfile(full_path):
            sha1 = write_blob(full_path)
            mode = "100644"
        elif os.path.isdir(full_path):
            sha1 = write_tree(full_path)
            mode = "40000"
        else:
            continue

        entry = f"{mode} {name}".encode() + b"\0" + bytes.fromhex(sha1)
        entries.append(entry)

    tree_content = b"".join(entries)
    return write_object("tree", tree_content)

def commit_tree(tree_sha, parent_sha=None, message=""):
    timestamp = int(time.time())
    author = "Ricky <ricky@gmail.com>"  # you can hardcode
    lines = []
    lines.append(f"tree {tree_sha}")
    if parent_sha:
        lines.append(f"parent {parent_sha}")
    lines.append(f"author {author} {timestamp} +0000")
    lines.append(f"committer {author} {timestamp} +0000")
    lines.append("")  # blank line before message
    lines.append(message)
    lines.append("")
    content = "\n".join(lines).encode()
    return write_object("commit", content)

def main():
    # You can use print statements as follows for debugging, they'll be visible when running tests.
    print("Logs from your program will appear here!", file=sys.stderr)

    # Uncomment this block to pass the first stage
    if len(sys.argv) < 2:
        raise RuntimeError("No command provided")
    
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

    elif command == "ls-tree":
        if len(sys.argv) != 4 or sys.argv[2] != "--name-only":
            raise RuntimeError("Usage: ls-tree --name-only <sha>")

        sha1 = sys.argv[3]
        object_path = os.path.join(".git", "objects", sha1[:2], sha1[2:])

        with open(object_path, "rb") as f:
            compressed_data = f.read()

        data = zlib.decompress(compressed_data)

        # Remove "tree <size>\0" header
        null_index = data.index(b"\x00")
        entries = data[null_index+1:]

        i = 0
        while i < len(entries):
            # mode SP filename NUL
            space_index = entries.index(b" ", i)
            mode = entries[i:space_index].decode()

            null_index = entries.index(b"\x00", space_index)
            filename = entries[space_index+1:null_index].decode()

            # 20-byte SHA1 binary
            sha_bytes = entries[null_index+1:null_index+21]

            # Print just filename
            print(filename)

            # Move pointer
            i = null_index + 21

    elif command == "write-tree":
        tree_sha = write_tree()
        print(tree_sha)

    elif command == "commit-tree":
        tree_sha = sys.argv[2]
        parent_sha = None
        message = ""

        # crude parser for args
        if "-p" in sys.argv:
            parent_sha = sys.argv[sys.argv.index("-p") + 1]
        if "-m" in sys.argv:
            message = sys.argv[sys.argv.index("-m") + 1]

        commit_sha = commit_tree(tree_sha, parent_sha, message)
        print(commit_sha)

    elif command == "clone":
        if len(sys.argv) != 4:
            raise RuntimeError("Usage: clone <repo_url> <target_dir>")
        repo_url = sys.argv[2]
        target_dir = sys.argv[3]

        clone_init(target_dir)
        refs = fetch_refs(repo_url)
        print("Remote refs:", refs, file=sys.stderr)

        if not refs:
            raise RuntimeError("No refs found from remote repo")

        # prefer HEAD → fallback to main/master → else first ref
        head_sha = refs.get("HEAD") \
                or refs.get("refs/heads/main") \
                or refs.get("refs/heads/master") \
                or list(refs.values())[0]

        fetch_pack(repo_url, head_sha, target_dir)

        ref_path = os.path.join(target_dir, ".git", "refs", "heads", "main")
        with open(ref_path, "w") as f:
            f.write(head_sha + "\n")

        print(f"Cloned into {target_dir}")



    else:
        raise RuntimeError(f"Unknown command #{command}")


if __name__ == "__main__":
    main()
