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

With optional integrations and the desktop window:

.. code-block:: bash

    uv pip install 'scitex-writer[all]'

LaTeX Setup
-----------

On Ubuntu or Debian, print the TeX Live package installation command:

.. code-block:: bash

    scitex-writer list-deps --apt

Install the listed packages. On macOS, run ``brew install yq``. On other
systems, follow the `Go yq installation guide <https://github.com/mikefarah/yq#install>`_.
Check that this command prints ``ready``.

.. code-block:: bash

    printf 'writer: ready\n' | yq -r '.writer'

Check the available LaTeX engines with
``scitex-writer list-engines``. To build the optional Writer-managed TeX Live
image, install Apptainer and run ``python -m pip install scitex-container`` in
the Writer environment. Then run
``scitex-writer containers install texlive --yes``.

Verification
------------

Verify the installation:

.. code-block:: bash

    scitex-writer --version
    scitex-writer --help
