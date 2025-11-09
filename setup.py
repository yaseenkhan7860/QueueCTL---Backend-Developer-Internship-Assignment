from setuptools import setup, find_packages

setup(
    name='queuectl',
    version='1.0.0',
    py_modules=['queuectl', 'queue_db', 'worker', 'config'],
    install_requires=[
        'click',
    ],
    entry_points={
        'console_scripts': [
            'queuectl = queuectl:cli',
        ],
    },
)