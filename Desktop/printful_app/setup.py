# setup.py
from setuptools import setup, find_packages

# Leggi requirements dal file
def read_requirements():
    """Legge requirements.txt e filtra i commenti"""
    requirements = []
    try:
        with open('requirements.txt', 'r') as f:
            for line in f:
                line = line.strip()
                # Salta commenti e righe vuote
                if line and not line.startswith('#'):
                    requirements.append(line)
    except FileNotFoundError:
        # Fallback requirements se file non trovato
        requirements = [
            'aiohttp>=3.9.0,<4.0.0',
            'click>=8.1.0,<9.0.0', 
            'pandas>=2.1.0,<3.0.0',
            'Pillow>=10.0.0,<11.0.0',
            'jsonschema>=4.17.0,<5.0.0',
            'python-dotenv>=1.0.0,<2.0.0'
        ]
    
    return requirements

# Leggi README per long_description
def read_long_description():
    """Legge README.md se disponibile"""
    try:
        with open('README.md', 'r', encoding='utf-8') as f:
            return f.read()
    except FileNotFoundError:
        return "OnlyOne Printful Integration - Sistema di pubblicazione prodotti"

setup(
    name="onlyone-printful-app",
    version="1.0.0",
    description="Sistema integrato per migrazione da Printify a Printful",
    long_description=read_long_description(),
    long_description_content_type="text/markdown",
    author="OnlyOne Team",
    author_email="dev@onlyone.com",
    url="https://github.com/onlyone/printful-app",
    
    # Package discovery
    packages=find_packages(where="src"),
    package_dir={"": "src"},
    
    # Include non-Python files
    include_package_data=True,
    package_data={
        "": ["*.json", "*.yml", "*.yaml", "*.txt", "*.md"],
    },
    
    # Dependencies
    install_requires=read_requirements(),
    
    # Optional dependencies
    extras_require={
        'dev': [
            'pytest>=7.4.0,<8.0.0',
            'pytest-asyncio>=0.23.0,<1.0.0',
            'pytest-mock>=3.12.0,<4.0.0',
            'black>=23.12.0,<24.0.0',
            'flake8>=6.1.0,<7.0.0',
            'mypy>=1.8.0,<2.0.0',
            'coverage>=7.4.0,<8.0.0'
        ],
        'optional': [
            'psutil>=5.9.0,<6.0.0',
            'httpx>=0.25.0,<1.0.0',
            'orjson>=3.9.0,<4.0.0',
            'tqdm>=4.66.0,<5.0.0',
            'rich>=13.7.0,<14.0.0'
        ]
    },
    
    # Entry points per CLI
    entry_points={
        'console_scripts': [
            'onlyone-printful=src.main:main',
            'printful-pilot=scripts.pilot_create_product:main',
            'printful-refresh=scripts.refresh_catalog:main',
            'printful-migrate=scripts.migrate_manifest:main',
        ],
    },
    
    # Classificazione PyPI
    classifiers=[
        "Development Status :: 4 - Beta",
        "Intended Audience :: Developers",
        "License :: OSI Approved :: MIT License",
        "Operating System :: OS Independent",
        "Programming Language :: Python :: 3",
        "Programming Language :: Python :: 3.8",
        "Programming Language :: Python :: 3.9", 
        "Programming Language :: Python :: 3.10",
        "Programming Language :: Python :: 3.11",
        "Programming Language :: Python :: 3.12",
        "Topic :: Internet :: WWW/HTTP :: Dynamic Content",
        "Topic :: Software Development :: Libraries :: Python Modules",
    ],
    
    # Python version requirement
    python_requires=">=3.8",
    
    # Project URLs
    project_urls={
        "Documentation": "https://docs.onlyone.com/printful-integration",
        "Source": "https://github.com/onlyone/printful-app",
        "Tracker": "https://github.com/onlyone/printful-app/issues",
    },
    
    # Keywords for PyPI search
    keywords="printful printify ecommerce print-on-demand automation api",
)