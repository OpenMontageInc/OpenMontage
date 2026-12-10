from setuptools import setup, find_packages

setup(
    name="openmontage",
    version="0.1.0",
    description="AI-Orchestrated Video Production Platform",
    packages=find_packages(),
    package_data={
        "montage_dz": [
            "brand/fonts/*.ttf",
            "brand/fonts/*.txt",
            "knowledge/*.json",
            "knowledge/*.md",
        ],
    },
    include_package_data=True,
    python_requires=">=3.10",
    install_requires=[
        "pyyaml>=6.0",
        "pydantic>=2.0",
        "jsonschema>=4.20",
        "python-dotenv>=1.0",
        "Pillow>=10.0",
        "requests>=2.31",
        "certifi>=2026.10.19",
        "google-genai>=1.0.0",
        "openai>=2.44.0",
        "arabic-reshaper>=3.0",
        "python-bidi>=0.4.2",
        "imageio-ffmpeg>=0.5",
    ],
)
