import pathlib
import tempfile
import unittest

from autometa.core import MusicFile
from autometa.tags import Tags
from autometa.util.tempcpy import TemporaryCopy


def _make_image(path: pathlib.Path, color: tuple[int, int, int]) -> None:
    """Write a small valid RGB image for picture metadata tests.

    :param path: Destination image path.
    :type path: pathlib.Path
    :param color: RGB pixel color.
    :type color: tuple[int, int, int]
    :return: None.
    :rtype: None
    """
    from PIL import Image

    Image.new("RGB", (2, 2), color).save(path)


def test_vorbis_picture_blocks():
    """Append covers and replace only the front, keeping unknown Vorbis data."""
    import base64
    from unittest.mock import patch

    from mutagen.flac import Picture

    tags = {"metadata_block_picture": ["unrecognized"]}
    with (
        tempfile.TemporaryDirectory() as tmp,
        patch("autometa.core.File", return_value=tags),
    ):
        media = MusicFile("sample.ogg")
        image = pathlib.Path(tmp) / "cover.png"
        _make_image(image, (10, 20, 30))
        media.add_picture(image, picture_type=4)
        media.add_picture(image)
        assert len(tags["metadata_block_picture"]) == 3
        _make_image(image, (30, 40, 50))
        media.add_picture(image, replace_existing=True)
        unknown, back, front = tags["metadata_block_picture"]
        assert unknown == "unrecognized"
        assert Picture(base64.b64decode(back)).type == 4
        assert Picture(base64.b64decode(front)).data == image.read_bytes()


class MusicFileMP3TestCase(unittest.TestCase):
    """Test MusicFile with MP3 files."""

    @classmethod
    def setUpClass(cls):
        """Set up test files."""
        cls.test_dir = pathlib.Path(__file__).parent
        cls.mp3_file = cls.test_dir / "silent.mp3"

        # Verify test file exists
        if not cls.mp3_file.exists():
            raise FileNotFoundError(f"Test file not found: {cls.mp3_file}")

    def test_set_title_mp3(self):
        """Test setting title tag on MP3 file."""
        with TemporaryCopy(self.mp3_file) as temp_copy:
            music = MusicFile(temp_copy)
            music[Tags.TITLE] = "Test Title"
            music.save()

            # Verify the tag was set
            music_read = MusicFile(temp_copy)
            self.assertEqual(music_read[Tags.TITLE], "Test Title")

    def test_set_artist_mp3(self):
        """Test setting artist tag on MP3 file."""
        with TemporaryCopy(self.mp3_file) as temp_copy:
            music = MusicFile(temp_copy)
            music[Tags.ARTIST] = "Test Artist"
            music.save()

            # Verify the tag was set
            music_read = MusicFile(temp_copy)
            self.assertEqual(music_read[Tags.ARTIST], "Test Artist")

    def test_set_album_mp3(self):
        """Test setting album tag on MP3 file."""
        with TemporaryCopy(self.mp3_file) as temp_copy:
            music = MusicFile(temp_copy)
            music[Tags.ALBUM] = "Test Album"
            music.save()

            # Verify the tag was set
            music_read = MusicFile(temp_copy)
            self.assertEqual(music_read[Tags.ALBUM], "Test Album")

    def test_set_multiple_tags_mp3(self):
        """Test setting multiple tags on MP3 file."""
        with TemporaryCopy(self.mp3_file) as temp_copy:
            music = MusicFile(temp_copy)
            music[Tags.TITLE] = "Multi Test Title"
            music[Tags.ARTIST] = "Multi Test Artist"
            music[Tags.ALBUM] = "Multi Test Album"
            music[Tags.GENRE] = "Test Genre"
            music[Tags.YEAR] = "2026"
            music.save()

            # Verify all tags were set
            music_read = MusicFile(temp_copy)
            self.assertEqual(music_read[Tags.TITLE], "Multi Test Title")
            self.assertEqual(music_read[Tags.ARTIST], "Multi Test Artist")
            self.assertEqual(music_read[Tags.ALBUM], "Multi Test Album")
            self.assertEqual(music_read[Tags.GENRE], "Test Genre")
            self.assertEqual(music_read[Tags.YEAR], "2026")

    def test_set_multiple_artists_mp3(self):
        """Test setting multiple artists on MP3 file (should be joined)."""
        with TemporaryCopy(self.mp3_file) as temp_copy:
            music = MusicFile(temp_copy)
            music[Tags.ARTIST] = ["Artist One", "Artist Two", "Artist Three"]
            music.save()

            # Verify the artists were joined with semicolon
            music_read = MusicFile(temp_copy)
            self.assertEqual(
                music_read[Tags.ARTIST], "Artist One; Artist Two; Artist Three"
            )

    def test_modify_existing_tag_mp3(self):
        """Test modifying an existing tag on MP3 file."""
        with TemporaryCopy(self.mp3_file) as temp_copy:
            # Set initial value
            music = MusicFile(temp_copy)
            music[Tags.TITLE] = "Original Title"
            music.save()

            # Modify the value
            music_modify = MusicFile(temp_copy)
            music_modify[Tags.TITLE] = "Modified Title"
            music_modify.save()

            # Verify the modification
            music_read = MusicFile(temp_copy)
            self.assertEqual(music_read[Tags.TITLE], "Modified Title")

    def test_get_nonexistent_tag_mp3(self):
        """Test getting a tag that doesn't exist returns None."""
        with TemporaryCopy(self.mp3_file) as temp_copy:
            music = MusicFile(temp_copy)
            self.assertIsNone(music[Tags.COMMENT])

    def test_replace_front_cover_mp3_preserves_other_picture_types(self):
        """Replacing a front cover retains non-front pictures and tags."""
        from mutagen.id3 import APIC
        from mutagen.mp3 import MP3

        with tempfile.TemporaryDirectory() as image_dir:
            image_root = pathlib.Path(image_dir)
            back_path = image_root / "back.png"
            first_cover_path = image_root / "first-cover.png"
            replacement_path = image_root / "replacement.png"
            _make_image(back_path, (10, 20, 30))
            _make_image(first_cover_path, (40, 50, 60))
            _make_image(replacement_path, (70, 80, 90))

            with TemporaryCopy(self.mp3_file) as temp_copy:
                audio = MP3(temp_copy)
                audio.tags.delall("APIC")
                audio.tags.add(
                    APIC(
                        encoding=3,
                        mime="image/png",
                        type=4,
                        desc="",
                        data=back_path.read_bytes(),
                    )
                )
                audio.tags.add(
                    APIC(
                        encoding=3,
                        mime="image/png",
                        type=3,
                        desc="front",
                        data=first_cover_path.read_bytes(),
                    )
                )
                audio.save()

                music = MusicFile(temp_copy)
                music[Tags.TITLE] = "Retained title"
                music.add_picture(
                    replacement_path, picture_type=3, replace_existing=True
                )
                music.add_picture(
                    replacement_path, picture_type=3, replace_existing=True
                )
                music.save()

                pictures = MP3(temp_copy).tags.getall("APIC")
                self.assertCountEqual([picture.type for picture in pictures], [3, 4])
                front_cover = next(picture for picture in pictures if picture.type == 3)
                back_cover = next(picture for picture in pictures if picture.type == 4)
                self.assertEqual(front_cover.data, replacement_path.read_bytes())
                self.assertEqual(back_cover.data, back_path.read_bytes())
                self.assertEqual(MusicFile(temp_copy)[Tags.TITLE], "Retained title")

    def test_add_picture_mp3(self):
        """Test adding a picture to an MP3 file."""
        from mutagen.mp3 import MP3

        with tempfile.TemporaryDirectory() as image_dir:
            image_path = pathlib.Path(image_dir) / "cover.png"
            _make_image(image_path, (20, 40, 60))

            with TemporaryCopy(self.mp3_file) as temp_copy:
                music = MusicFile(temp_copy)
                music.add_picture(image_path, picture_type=3)
                music.save()

                pictures = MP3(temp_copy).tags.getall("APIC")
                front_covers = [picture for picture in pictures if picture.type == 3]
                self.assertTrue(front_covers)
                inserted_picture = next(
                    picture
                    for picture in front_covers
                    if picture.data == image_path.read_bytes()
                )
                self.assertEqual(inserted_picture.mime, "image/png")


class MusicFileFLACTestCase(unittest.TestCase):
    """Test MusicFile with FLAC files."""

    @classmethod
    def setUpClass(cls):
        """Set up test files."""
        cls.test_dir = pathlib.Path(__file__).parent
        cls.flac_file = cls.test_dir / "silent.flac"

        # Verify test file exists
        if not cls.flac_file.exists():
            raise FileNotFoundError(f"Test file not found: {cls.flac_file}")

    def test_set_title_flac(self):
        """Test setting title tag on FLAC file."""
        with TemporaryCopy(self.flac_file) as temp_copy:
            music = MusicFile(temp_copy)
            music[Tags.TITLE] = "Test Title FLAC"
            music.save()

            # Verify the tag was set
            music_read = MusicFile(temp_copy)
            self.assertEqual(music_read[Tags.TITLE], "Test Title FLAC")

    def test_set_artist_flac(self):
        """Test setting artist tag on FLAC file."""
        with TemporaryCopy(self.flac_file) as temp_copy:
            music = MusicFile(temp_copy)
            music[Tags.ARTIST] = "Test Artist FLAC"
            music.save()

            # Verify the tag was set
            music_read = MusicFile(temp_copy)
            self.assertEqual(music_read[Tags.ARTIST], "Test Artist FLAC")

    def test_set_album_flac(self):
        """Test setting album tag on FLAC file."""
        with TemporaryCopy(self.flac_file) as temp_copy:
            music = MusicFile(temp_copy)
            music[Tags.ALBUM] = "Test Album FLAC"
            music.save()

            # Verify the tag was set
            music_read = MusicFile(temp_copy)
            self.assertEqual(music_read[Tags.ALBUM], "Test Album FLAC")

    def test_set_multiple_tags_flac(self):
        """Test setting multiple tags on FLAC file."""
        with TemporaryCopy(self.flac_file) as temp_copy:
            music = MusicFile(temp_copy)
            music[Tags.TITLE] = "Multi Test Title FLAC"
            music[Tags.ARTIST] = "Multi Test Artist FLAC"
            music[Tags.ALBUM] = "Multi Test Album FLAC"
            music[Tags.GENRE] = "Test Genre FLAC"
            music[Tags.YEAR] = "2026"
            music.save()

            # Verify all tags were set
            music_read = MusicFile(temp_copy)
            self.assertEqual(music_read[Tags.TITLE], "Multi Test Title FLAC")
            self.assertEqual(music_read[Tags.ARTIST], "Multi Test Artist FLAC")
            self.assertEqual(music_read[Tags.ALBUM], "Multi Test Album FLAC")
            self.assertEqual(music_read[Tags.GENRE], "Test Genre FLAC")
            self.assertEqual(music_read[Tags.YEAR], "2026")

    def test_set_multiple_artists_flac(self):
        """Test setting multiple artists on FLAC file (stored as list)."""
        with TemporaryCopy(self.flac_file) as temp_copy:
            music = MusicFile(temp_copy)
            music[Tags.ARTIST] = ["Artist One", "Artist Two", "Artist Three"]
            music.save()

            # Verify the artists are stored as a list
            music_read = MusicFile(temp_copy)
            artists = music_read[Tags.ARTIST]
            self.assertIsInstance(artists, list)
            self.assertEqual(len(artists), 3)
            self.assertIn("Artist One", artists)
            self.assertIn("Artist Two", artists)
            self.assertIn("Artist Three", artists)

    def test_set_single_artist_returns_string_flac(self):
        """Test setting single artist returns a string, not a list."""
        with TemporaryCopy(self.flac_file) as temp_copy:
            music = MusicFile(temp_copy)
            music[Tags.ARTIST] = "Single Artist"
            music.save()

            # Verify single value returns as string
            music_read = MusicFile(temp_copy)
            artist = music_read[Tags.ARTIST]
            self.assertIsInstance(artist, str)
            self.assertEqual(artist, "Single Artist")

    def test_modify_existing_tag_flac(self):
        """Test modifying an existing tag on FLAC file."""
        with TemporaryCopy(self.flac_file) as temp_copy:
            # Set initial value
            music = MusicFile(temp_copy)
            music[Tags.TITLE] = "Original Title FLAC"
            music.save()

            # Modify the value
            music_modify = MusicFile(temp_copy)
            music_modify[Tags.TITLE] = "Modified Title FLAC"
            music_modify.save()

            # Verify the modification
            music_read = MusicFile(temp_copy)
            self.assertEqual(music_read[Tags.TITLE], "Modified Title FLAC")

    def test_get_nonexistent_tag_flac(self):
        """Test getting a tag that doesn't exist returns None."""
        with TemporaryCopy(self.flac_file) as temp_copy:
            music = MusicFile(temp_copy)
            self.assertIsNone(music[Tags.COMMENT])

    def test_replace_front_cover_flac_preserves_other_picture_types(self):
        """Replacing a front cover retains non-front pictures and tags."""
        from mutagen.flac import FLAC

        with tempfile.TemporaryDirectory() as image_dir:
            image_root = pathlib.Path(image_dir)
            back_path = image_root / "back.png"
            first_cover_path = image_root / "first-cover.png"
            replacement_path = image_root / "replacement.png"
            _make_image(back_path, (10, 20, 30))
            _make_image(first_cover_path, (40, 50, 60))
            _make_image(replacement_path, (70, 80, 90))

            with TemporaryCopy(self.flac_file) as temp_copy:
                music = MusicFile(temp_copy)
                music[Tags.TITLE] = "Retained title"
                music.add_picture(back_path, picture_type=4)
                music.add_picture(first_cover_path, picture_type=3)
                music.add_picture(
                    replacement_path, picture_type=3, replace_existing=True
                )
                music.add_picture(
                    replacement_path, picture_type=3, replace_existing=True
                )
                music.save()

                pictures = FLAC(temp_copy).pictures
                self.assertCountEqual([picture.type for picture in pictures], [3, 4])
                front_cover = next(picture for picture in pictures if picture.type == 3)
                back_cover = next(picture for picture in pictures if picture.type == 4)
                self.assertEqual(front_cover.data, replacement_path.read_bytes())
                self.assertEqual(back_cover.data, back_path.read_bytes())
                self.assertEqual(MusicFile(temp_copy)[Tags.TITLE], "Retained title")

    def test_add_picture_flac(self):
        """Test adding a picture to a FLAC file."""
        from mutagen.flac import FLAC

        with tempfile.TemporaryDirectory() as image_dir:
            image_path = pathlib.Path(image_dir) / "cover.png"
            _make_image(image_path, (20, 40, 60))

            with TemporaryCopy(self.flac_file) as temp_copy:
                music = MusicFile(temp_copy)
                music.add_picture(image_path, picture_type=3)
                music.save()

                pictures = FLAC(temp_copy).pictures
                self.assertEqual(len(pictures), 1)
                self.assertEqual(pictures[0].type, 3)
                self.assertEqual(pictures[0].mime, "image/png")
                self.assertEqual(pictures[0].data, image_path.read_bytes())


if __name__ == "__main__":
    unittest.main()
