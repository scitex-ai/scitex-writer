Installation
============

Requirements
------------

- Python 3.10 or higher
- A LaTeX toolchain to build PDFs
- A working ``yq`` on ``PATH`` to read the manuscript configuration

Install from PyPI
-----------------

.. code-block:: bash

    pip install scitex-writer

Install from Source
-------------------

.. code-block:: bash

    git clone https://github.com/scitex-ai/scitex-writer.git
    cd scitex-writer
    pip install -e .

For development:

.. code-block:: bash

    pip install -e ".[dev]"

With the desktop editor and optional integrations:

.. code-block:: bash

    uv pip install 'scitex-writer[all]'

LaTeX Setup
-----------

On Ubuntu or Debian, run the command printed by ``scitex-writer list-deps
--apt`` as root or with ``sudo``. If that command omits ``yq``, install it
separately before compiling. The YAML check should print ``ready``.

.. code-block:: bash

    scitex-writer list-deps --apt
    sudo apt-get install -y yq jq       # if yq is missing from the printed command
    printf 'writer: ready\n' | yq -r '.writer'

If Writer reports missing LaTeX tools, install the packages printed by
``scitex-writer list-deps --apt`` and retry. On macOS, use ``brew install yq``.
On other systems, follow the `Go yq installation guide
<https://github.com/mikefarah/yq#install>`_. Run ``scitex-writer list-engines``
to check which LaTeX engines are available.

To build the optional Writer-managed TeX Live
image, install Apptainer and run ``python -m pip install scitex-container`` in
the Writer environment. Then run
``scitex-writer containers install texlive --yes``.

Verification
------------

Verify the installation:

.. code-block:: bash

    scitex-writer --version
    scitex-writer --help
