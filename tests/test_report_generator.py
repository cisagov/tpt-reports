"""Tests for report_generator."""

# Standard Python Libraries
import json
import os
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch

# Third-Party Libraries
import pandas as pd
import pikepdf
import pytest
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import Table

# cisagov Libraries
from tpt_reports import report_generator

TEST_JSON_FILE = "tests/data/test.json"


@pytest.fixture
def test_payloads_dataframe():
    """Define a fixture for the payloads DataFrame."""
    with open(TEST_JSON_FILE, encoding="utf-8") as file:
        data = json.load(file)
        return pd.DataFrame.from_dict(data["phishing_assessment"]["payloads"])


@pytest.fixture
def test_dictionary():
    """Define a fixture for the test JSON dictionary."""
    with open(TEST_JSON_FILE, encoding="utf-8") as file:
        return json.load(file)


def test_format_table(test_payloads_dataframe):
    """Verify that format_table works correctly."""
    # Define test parameters
    header_style = ParagraphStyle(name="test_table", fontSize=12)
    body = ParagraphStyle(name="body", leading=14, fontSize=12)
    column_widths = [inch, inch, inch, inch, inch, inch, inch, inch]
    column_style_list = [body, body, body, body, body, body, body, body]

    # Call the format_table function with test data
    table = report_generator.format_table(
        test_payloads_dataframe, header_style, column_widths, column_style_list
    )

    # Perform assertions to check the table's properties
    assert isinstance(test_payloads_dataframe, pd.DataFrame)
    assert isinstance(table, Table)

    # Validate the number of rows and columns in the table
    # The table value includes the header row so + 1 is needed
    assert table._nrows == len(test_payloads_dataframe) + 1
    assert table._ncols == len(test_payloads_dataframe.columns)

    # Validate the attribute and content of the first row
    assert table._cellvalues[0][0].text == "border_protection"
    assert table._cellvalues[1][0].text == "N"

    # Validate the attribute and content of the last row
    assert table._cellvalues[0][7].text == "payload_description"
    assert table._cellvalues[1][7].text == "Test payload"


def test_report_gen(test_dictionary, tmp_path, monkeypatch, capsys):
    """Verify that the generated key opens an AES-256 encrypted report."""
    monkeypatch.setenv("TPT_REPORT_KEY", "")
    info = test_dictionary["tpt_info"]
    info["output_directory"] = str(tmp_path)
    doc = report_generator.report_gen(info, test_dictionary["payloads_clean"])

    filename = f"TPT_Report_{report_generator.TODAYS_DATE_FOR_FILE_NAME}_test.pdf"
    assert Path(doc.filename) == tmp_path / filename
    assert doc.pagesize == letter
    key = os.environ["TPT_REPORT_KEY"]
    assert capsys.readouterr().out == f"REPORT KEY: {key}\n"
    with pytest.raises(pikepdf.PasswordError):
        pikepdf.Pdf.open(doc.filename)
    with pytest.raises(pikepdf.PasswordError):
        pikepdf.Pdf.open(doc.filename, password=key + "x")
    with pikepdf.Pdf.open(doc.filename, password=key) as pdf:
        assert pdf.encryption.R == 6
        assert pdf.encryption.bits == 256
        assert pdf.allow.modify_assembly
        assert len(pdf.pages) == 3


def test_encryption_failure(test_dictionary, tmp_path, monkeypatch, capsys):
    """Do not leave a plaintext PDF or announce a key if encryption fails."""
    monkeypatch.setenv("TPT_REPORT_KEY", "")
    info = test_dictionary["tpt_info"]
    info["output_directory"] = str(tmp_path)
    with patch.object(pikepdf.Pdf, "save", side_effect=OSError):
        with pytest.raises(OSError):
            report_generator.report_gen(info, test_dictionary["payloads_clean"])

    assert not list(tmp_path.glob("*.pdf"))
    assert not os.environ["TPT_REPORT_KEY"]
    assert "REPORT KEY:" not in capsys.readouterr().out


@patch("tpt_reports.report_generator.utils.ImageReader")
@patch("tpt_reports.report_generator.Image")
class TestGetImage(TestCase):
    """Tests for the get_image function."""

    def test_get_image_invalid_params(self, mock_image, mock_image_reader):
        """Test that get_image raises an exception when given invalid arguments."""
        # Setup test data
        bad_path = 1
        bad_width = "not a number"

        # Assert that a TypeError is raised
        with self.assertRaises(TypeError):
            report_generator.get_image(path=bad_path, width=bad_width)

    def test_get_image_returns_image(self, mock_image, mock_image_reader):
        """Test that the get_image function returns an Image object."""
        # Setup test data
        path = "test_path"
        width = 72.0

        # Mock the getSize method of the ImageReader class (width, height)
        mock_image_reader().getSize.return_value = (50, 100)

        # Expected aspect value is 2.0 based on getSize (height / width)
        # Set the expected height based on (getSize height * aspect value)
        expected_height = 144.0

        # Run the get_image function with test data
        result = report_generator.get_image(path=path, width=width)

        # Confirm Image() called with expected args and height calculated
        mock_image.assert_called_once_with(path, width=width, height=expected_height)

        # Confirm return value is an Image object
        assert result == mock_image.return_value
