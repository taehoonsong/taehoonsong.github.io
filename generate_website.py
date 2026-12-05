import contextlib
import datetime as dt
import itertools
import json
import shutil
from pathlib import Path
from typing import TypedDict
from zoneinfo import ZoneInfo

import frontmatter
import pypandoc
from jinja2 import Environment, FileSystemLoader, select_autoescape
from slugify import slugify

SRC_PATH = Path("content")
OUTPUT_PATH = Path("pages")
TEMPLATE_PATH = Path("templates")
FILTER_PATH = Path("filters")
STATIC_DIR = Path("static")
PET_DIR = STATIC_DIR / "img" / "pets"
PET_DIR.mkdir(exist_ok=True, parents=True)


class SocialMediaLink(TypedDict):
    label: str
    url: str
    svg_path: str
    svg_data: str


class BlogPost(TypedDict):
    title: str
    date: dt.datetime
    summary: str
    file_path: str


class BlogPostIndex(TypedDict):
    posts: list[BlogPost]
    posts_by_year: list[tuple[int, list[BlogPost]]]


class PetImage(TypedDict):
    img_path: str


class PetGallery(TypedDict):
    pet_images: list[PetImage]


def latex_escape(value: str) -> str:
    # Order matters: backslash must be first so already-escaped sequences
    # don't get double-escaped when the replacement text is processed.
    replacements = [
        ("\\", r"\textbackslash{}"),
        ("&", r"\&"),
        ("%", r"\%"),
        ("$", r"\$"),
        ("#", r"\#"),
        ("_", r"\_"),
        ("{", r"\{"),
        ("}", r"\}"),
        ("~", r"\textasciitilde{}"),
        ("^", r"\textasciicircum{}"),
    ]
    for char, escaped in replacements:
        value = value.replace(char, escaped)
    return value


def clean_output_path() -> None:
    with contextlib.suppress(FileNotFoundError):
        shutil.rmtree(OUTPUT_PATH)


def copy_static_to_output() -> None:
    for item in STATIC_DIR.iterdir():
        if item.is_dir():
            shutil.copytree(item, f"{OUTPUT_PATH}/{item.name}")
        else:
            shutil.copy(item, f"{OUTPUT_PATH}/{item.name}")


def get_blog_metadata(file: Path) -> BlogPost:
    meta: BlogPost = frontmatter.load(file).metadata
    meta["file_path"] = f"{slugify(file.stem)}.html"
    return meta


def _valid_blog_post(path: Path) -> bool:
    return all((path.is_file(), path.suffix.lower() == ".md", "draft" not in path.stem.lower()))


def get_blog_post_data() -> BlogPostIndex:
    post_list = [get_blog_metadata(post) for post in sorted(SRC_PATH.iterdir()) if _valid_blog_post(post)]
    post_list.sort(key=lambda x: x.get("date") or dt.datetime.min, reverse=True)

    posts_by_year = [(year, list(posts)) for year, posts in itertools.groupby(post_list, key=lambda x: x["date"].year)]

    return {"posts": post_list, "posts_by_year": posts_by_year}


def get_pet_data() -> PetGallery:
    static_str = str(STATIC_DIR)
    return {
        "pet_images": [{"img_path": str(path)[len(static_str) :]} for path in sorted(PET_DIR.iterdir())],
    }


def get_portfolio_data() -> dict:
    path = SRC_PATH / "resume.json"
    with path.open(encoding="utf-8", errors="ignore") as f:
        data = json.load(f)

    # Make fullname
    data["name"] = f"{data['first_name']} {data['last_name']}"

    if not data.get("social_media_links"):
        return data

    # Add svg data for each social link
    social_media_links: list[SocialMediaLink] = data["social_media_links"]

    for link in social_media_links:
        svg_path = link.get("svg_path")
        if svg_path is None:
            continue

        # errors="ignore" drops invalid bytes
        # acceptable because the SVG files are known to be valid UTF-8.
        link["svg_data"] = Path(STATIC_DIR, svg_path).read_text(encoding="utf-8", errors="ignore")

    return data


def render_template(template_name: str, export_path: Path, env: Environment, data: dict) -> None:
    jinja_temp = env.get_template(template_name)
    content = jinja_temp.render(**data)

    export_path.parent.mkdir(exist_ok=True, parents=True)
    export_path.write_text(content, encoding="utf-8")


def render_posts() -> None:
    t = TEMPLATE_PATH / "post.html"
    lua_filters = [f"{FILTER_PATH}/{lf.name}" for lf in FILTER_PATH.iterdir()]
    out_path = OUTPUT_PATH / "posts"
    out_path.mkdir(exist_ok=True)

    figures_src = SRC_PATH / "figures"
    if figures_src.exists():
        shutil.copytree(figures_src, out_path / "figures")

    for file in SRC_PATH.iterdir():
        if _valid_blog_post(file):
            pypandoc.convert_file(
                source_file=file,
                to="html5",
                format="gfm",
                filters=lua_filters,
                extra_args=(f"--template={t}", "--toc", "--math-method=mathjax"),
                outputfile=out_path / f"{get_blog_metadata(file).get('file_path')}",
            )


def main() -> None:
    clean_output_path()

    OUTPUT_PATH.mkdir(exist_ok=True)
    copy_static_to_output()

    loader = FileSystemLoader(TEMPLATE_PATH)

    # Data to pass into Jinja templates
    portfolio_data = get_portfolio_data()
    blog_data = get_blog_post_data()
    time_data = {
        "now": dt.datetime.now(tz=ZoneInfo("America/New_York")),
        "strftime": dt.datetime.strftime,
        "to_date": dt.datetime.fromisoformat,
    }
    pet_data = get_pet_data()

    data = portfolio_data | blog_data | time_data | pet_data

    # Render landing page
    index_env = Environment(loader=loader, autoescape=select_autoescape())
    render_template("index.html", OUTPUT_PATH / "index.html", index_env, data)

    # Render index of blog posts
    render_template("post_index.html", OUTPUT_PATH / "posts" / "index.html", index_env, data)

    # Render pet gallery
    render_template("pets.html", OUTPUT_PATH / "pets.html", index_env, data)

    # Render tex that will be converted to PDF later by pdflatex
    resume_env = Environment(
        loader=loader,
        block_start_string="<BLOCK>",
        block_end_string="</BLOCK>",
        variable_start_string="<VAR>",
        variable_end_string="</VAR>",
        autoescape=False,  # ruff: ignore[jinja2-autoescape-false]
    )
    resume_env.filters["latex_escape"] = latex_escape
    render_template("resume.tex", OUTPUT_PATH / "resume.tex", resume_env, data)

    # Render markdown posts to html using pypandoc
    render_posts()


if __name__ == "__main__":
    main()
