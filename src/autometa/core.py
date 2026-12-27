import base64
import io
import mimetypes
import typing
from pathlib import Path

from mutagen import File, FileType, MutagenError
from mutagen.flac import FLAC, Picture
from mutagen.id3 import APIC, Frames

import autometa.tags
from autometa.types import FileTypes, PathLike


class UnsupportedFileTypeError(Exception):
    """Exception raised for unsupported file types."""

    pass


class MusicFile:
    def __init__(self, file: PathLike):
        self._path = Path(file)
        ext = self._path.suffix.lower().lstrip(".")

        try:
            self._tag_map = autometa.tags.get_tag_map(ext)
        except NotImplementedError as e:
            raise UnsupportedFileTypeError(
                f"File type '{ext}' is not supported for file: {file}"
            ) from e

        self._ext = ext
        self._file: FileType = File(file)
        self._file_type = type(self._file)

    @property
    def path(self) -> Path:
        return self._path

    @property
    def file_type(self):
        return self._file_type

    def __getitem__(
        self, tag: str | autometa.tags.Tags
    ) -> typing.Union[str, list[str], None]:
        """Get a tag value. Returns None if tag doesn't exist.

        For FLAC files with multiple values, returns a list.
        For FLAC files with single value, returns a string.
        For MP3 files, always returns a string or None.
        """
        if isinstance(tag, autometa.tags.Tags):
            mapped_tag = self._tag_map[tag.value]
        else:
            mapped_tag = self._tag_map[tag]

        # Handle different file types
        if self._ext in (FileTypes.FLAC, FileTypes.OGG):
            # FLAC/OGG use Vorbis Comments which support multiple values
            values = self._file.get(mapped_tag, [])
            if not values:
                return None
            # Return single value as string, multiple values as list
            return values[0] if len(values) == 1 else values
        else:  # MP3
            frame = self._file.get(mapped_tag)
            if frame is None:
                return None
            # ID3 frames have a 'text' attribute
            if hasattr(frame, "text"):
                return str(frame.text[0]) if frame.text else None
            return str(frame)

    def __setitem__(
        self,
        tag: str | autometa.tags.Tags,
        value: typing.Union[str, list[str]],
    ) -> None:
        """Set a tag value.

        For FLAC files: accepts string or list of strings for multiple values.
        For MP3 files: accepts string or list (list will be joined with '; ').
        """
        if isinstance(tag, autometa.tags.Tags):
            mapped_tag = self._tag_map[tag.value]
        else:
            mapped_tag = self._tag_map[tag]

        # Handle different file types
        if self._ext in (FileTypes.FLAC, FileTypes.OGG):
            # FLAC/OGG accept lists directly
            if isinstance(value, list):
                self._file[mapped_tag] = value
            else:
                self._file[mapped_tag] = [value]
        else:  # MP3
            # MP3 ID3 frames need proper frame classes
            frame_class = Frames.get(mapped_tag)

            if frame_class is None:
                # Fallback for unknown frames
                self._file[mapped_tag] = value
            else:
                # Handle multiple values by joining with semicolon
                if isinstance(value, list):
                    value = "; ".join(value)

                # Create the appropriate ID3 frame
                # encoding=3 is UTF-8
                self._file[mapped_tag] = frame_class(encoding=3, text=value)

    def add_picture(
        self,
        image_path: PathLike,
        mime_type: str | None = None,
        picture_type: int = 3,
        description: str = "",
        replace_existing: bool = False,
    ) -> None:
        """Add a picture/album art to the file.

        The existing picture type is left intact by default. Set
        replace_existing to replace all pictures of the requested type.

        :param image_path: Path to the image file.
        :type image_path: PathLike
        :param mime_type: MIME type, detected from the image when omitted.
        :type mime_type: str | None
        :param picture_type: ID3 picture type, with 3 denoting a front cover.
        :type picture_type: int
        :param description: Optional picture description.
        :type description: str
        :param replace_existing: Whether to replace pictures of this type.
        :type replace_existing: bool
        :return: None.
        :rtype: None
        :raises OSError: If the image file cannot be read.
        :raises ValueError: If the file does not contain a decodable image.
        """
        with open(image_path, "rb") as img_file:
            image_data = img_file.read()

        # Decode the image before changing the audio file's in-memory tags.
        from PIL import Image

        try:
            with Image.open(io.BytesIO(image_data)) as image:
                image.load()
                width, height = image.size
                image_format = image.format
                depth = len(image.getbands()) * 8
        except (Image.DecompressionBombError, OSError, ValueError) as exc:
            raise ValueError(f"Invalid image file {image_path}: {exc}") from exc

        # Prefer the decoded image format so mismatched filename suffixes do not
        # result in an incorrect embedded MIME type.
        if mime_type is None:
            mime_type = Image.MIME.get(image_format)
            if mime_type is None:
                mime_type, _ = mimetypes.guess_type(image_path)
            if mime_type is None or not mime_type.startswith("image/"):
                mime_type = "image/jpeg"

        if self._ext in (FileTypes.FLAC, FileTypes.OGG):
            picture = Picture()
            picture.data = image_data
            picture.type = picture_type
            picture.mime = mime_type
            picture.desc = description
            picture.width = width
            picture.height = height
            picture.depth = depth

            if isinstance(self._file, FLAC):
                if replace_existing:
                    retained = [
                        p for p in self._file.pictures if p.type != picture_type
                    ]
                    self._file.clear_pictures()
                    for existing in retained:
                        self._file.add_picture(existing)
                self._file.add_picture(picture)
            else:  # OGG Vorbis
                picture_values = []
                for encoded in self._file.get("metadata_block_picture", []):
                    if replace_existing:
                        try:
                            existing = Picture(base64.b64decode(encoded, validate=True))
                        except (ValueError, MutagenError):
                            # Keep unrecognized blocks rather than discarding other artwork.
                            pass
                        else:
                            if existing.type == picture_type:
                                continue
                    picture_values.append(encoded)
                picture_values.append(base64.b64encode(picture.write()).decode("ascii"))
                self._file["metadata_block_picture"] = picture_values

        else:  # MP3
            if self._file.tags is None:
                self._file.add_tags()

            picture = APIC(
                encoding=3,  # UTF-8
                mime=mime_type,
                type=picture_type,
                desc=description,
                data=image_data,
            )
            retained = [
                frame
                for frame in self._file.tags.getall("APIC")
                if not replace_existing or frame.type != picture_type
            ]
            # Mutagen keys APIC frames by description, even across picture types.
            descriptions = {frame.desc for frame in retained}
            if picture.desc in descriptions:
                label = description or (
                    "Front cover" if picture_type == 3 else "Picture"
                )
                picture.desc = label
                suffix = 2
                while picture.desc in descriptions:
                    picture.desc = f"{label} ({suffix})"
                    suffix += 1
            self._file.tags.setall("APIC", [*retained, picture])

    def save(self) -> None:
        """Save changes to the file."""
        self._file.save()
