"""Get the model files: from the add-on's config folder, or from Hugging Face with the user's own account."""
import hashlib
import logging
import os
import time
import urllib.error
import urllib.request

log = logging.getLogger("neutts")
REPO = "neuphonic/neutts-mini-1"
REVISION = "0d00c58515ae2063ef41a9781a64005a0bab6ed0"  # the one NeuTTS 2.0.1 was released with
PAGE = f"https://huggingface.co/{REPO}"
MODEL = {
    "neutts-backbone-q8_0.gguf": "03385d49ed39ff33cb560cb996b4d687c2bd504d9f9cc4bc1e829ee6deb7c119",
    "neutts-decoder-q8_0.gguf": "3d08dd4dc9ba827b15aa14dc6e3f84bf5fee78d72f4e70ceb204090025bdc72d",
}
ENCODER = "neutts-voice-encoder-q8_0.gguf"  # only for making a voice
ENCODER_SHA256 = "716fae94ff76eabd4dca162e6b07f37f4c8b020478bf67ee84dc0b7f9a7a4f08"
JAPANESE = {
    "japanese/COPYING": "f4eca42ebd930e2c6e57fca58319d989bebcd1510cb7714b149c50f5425135ea",
    "japanese/char.bin": "888ee94c5a8a7a26d24ab3f1b7155441351954fd51ea06b4a2f78bd742492b2f",
    "japanese/left-id.def": "db1adac8a7f9e5854cd82ea044c85115249206c8181b9d88cf92ae2ee5e87b84",
    "japanese/matrix.bin": "62fd16b4f64c851d5dc352ef0d5740c5fc83ddc7c203b2b0b1fc5271969a14ce",
    "japanese/pos-id.def": "3460aa742053085af47cdfc889a1e0e6f557e89b406e501ba81c9ccc286de0c7",
    "japanese/rewrite.def": "7f7c8dfbfe24092e8a149a9b6e0a3a7f1c2cf37d6c3dc29d1cccc6c004da9c1c",
    "japanese/right-id.def": "db1adac8a7f9e5854cd82ea044c85115249206c8181b9d88cf92ae2ee5e87b84",
    "japanese/sys.dic": "ca57d9029691a70a5dfb99afc2844180256161d7130da65b1a867510e129b9a6",
    "japanese/unk.dic": "ce97851ecda075914fa3ffe7294a1ab34ee4f6d56ba6bf9197d74143b5dffbfe",
}


class NeedsUser(Exception):
    """Trying again will not help: the user has to do something."""


def fetch(name: str, sha256: str, target: str, token: str) -> None:
    request = urllib.request.Request(f"{PAGE}/resolve/{REVISION}/{name}")
    # unredirected: the token is for Hugging Face only, not for the file server it redirects to
    request.add_unredirected_header("Authorization", f"Bearer {token}")
    os.makedirs(os.path.dirname(target), exist_ok=True)
    part, digest = target + ".part", hashlib.sha256()
    try:
        with urllib.request.urlopen(request, timeout=60) as r, open(part, "wb") as f:
            while block := r.read(1 << 20):
                f.write(block)
                digest.update(block)
    except urllib.error.HTTPError as err:
        if err.code == 401:
            raise NeedsUser("Hugging Face does not accept the token in hf_token") from None
        if err.code == 403:
            raise NeedsUser(f"this token cannot open the model: accept the terms at {PAGE} with the same account, and "
                            "give the token read access") from None
        raise
    if digest.hexdigest() != sha256:
        os.remove(part)
        raise OSError(f"{name}: the download is damaged")
    os.replace(part, target)  # so a file that exists is complete


def find_encoder(folder: str, own_folder: str) -> str | None:
    return next((p for d in (own_folder, folder) if os.path.exists(p := os.path.join(d, ENCODER))), None)


def get_encoder(folder: str, own_folder: str, token: str) -> str:
    """The voice encoder's file, downloaded the first time a voice is made. One attempt: somebody is waiting for it."""
    if path := find_encoder(folder, own_folder):
        return path
    if not token:
        raise NeedsUser("making voices needs one more file from Hugging Face: put your token in the hf_token option and "
                        "restart the add-on")
    log.info("downloading %s", ENCODER)
    path = os.path.join(folder, ENCODER)
    try:
        fetch(ENCODER, ENCODER_SHA256, path, token)
    except OSError as err:
        raise NeedsUser(f"the download from Hugging Face failed ({err}); try again") from None
    return path


def get(folder: str, own_folder: str, token: str, japanese: bool) -> str:
    """The folder with the model files. Downloads what is missing, and tries again when the connection fails."""
    files = MODEL | (JAPANESE if japanese else {})
    if all(os.path.exists(os.path.join(own_folder, name)) for name in files):
        log.info("using the model files in the add-on's config folder")
        return own_folder
    wait = 10
    while missing := [n for n in files if not os.path.exists(os.path.join(folder, n))]:
        if not token:
            raise NeedsUser(f"the model needs your Hugging Face account: accept the terms at {PAGE}, create a token with read "
                            "access at https://huggingface.co/settings/tokens and put it in the hf_token option")
        try:
            for name in missing:
                log.info("downloading %s", name)
                fetch(name, files[name], os.path.join(folder, name), token)
        except OSError as err:  # URLError and HTTPError are OSErrors
            log.warning("download failed (%s); trying again in %d s", err, wait)
            time.sleep(wait)
            wait = min(wait * 2, 600)
    return folder
