# Configuration file for the Sphinx documentation builder.
#
# For the full list of built-in configuration values, see the documentation:
# https://www.sphinx-doc.org/en/master/usage/configuration.html

# -- Project information -----------------------------------------------------
# https://www.sphinx-doc.org/en/master/usage/configuration.html#project-information
import os
import sys

sys.path.insert(0, os.path.abspath('../../'))

project = 'SatSim'
copyright = '2026, Chris DeFrancisci'
author = 'Chris DeFrancisci'
release = '0.0'

# -- General configuration ---------------------------------------------------
# https://www.sphinx-doc.org/en/master/usage/configuration.html#general-configuration

extensions = [
    'sphinx.ext.autodoc',
    'sphinx.ext.mathjax',
]

templates_path = ['_templates']
exclude_patterns = ['_build', 'Thumbs.db', '.DS_Store']
autodoc_member_order = 'groupwise'  # could also use 'bysource'

autodoc_default_options = {
    'members': True,
    'private-members': True,
    'undoc-members': True,
}

mathjax3_config = {
    'tex': {
        'macros': {
            'vector': [r'\boldsymbol{\mathbf{#1}}', 1],     # \myvector{v}
        },
        'packages': {'[+]': ['mathtools']}
    },
    'loader': {'load': ['[tex]/mathtools']},
}

# -- Options for HTML output -------------------------------------------------
# https://www.sphinx-doc.org/en/master/usage/configuration.html#options-for-html-output

html_theme = 'alabaster'
html_static_path = ['_static']