"""Docker legacy/OCI identity validation using tiny synthetic archives."""
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import tarfile
import tempfile
import unittest

spec=importlib.util.spec_from_file_location('verify_release',Path(__file__).resolve().parents[1]/'docker/ci/verify_release.py')
release=importlib.util.module_from_spec(spec)
spec.loader.exec_module(release)


class ImageArchiveTests(unittest.TestCase):
    def fixture(self,oci=False,corrupt=False):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        path=Path(temp.name)/'images.tar'
        config=b'{"architecture":"amd64","os":"linux"}'
        config_digest='sha256:'+hashlib.sha256(config).hexdigest()
        root=b'{"schemaVersion":2,"manifests":[]}'
        root_digest='sha256:'+hashlib.sha256(root).hexdigest()
        tag='cityreport-ci-backend:latest'
        def add(archive,name,data):
            info=tarfile.TarInfo(name)
            info.size=len(data)
            archive.addfile(info,io.BytesIO(data))
        with tarfile.open(path,'w') as archive:
            add(archive,'config.json',config)
            add(archive,'manifest.json',json.dumps([{'Config':'config.json','RepoTags':[tag],'Layers':[]}]).encode())
            if oci:
                add(archive,'index.json',json.dumps({'manifests':[{'digest':root_digest,
                    'annotations':{'io.containerd.image.name':'docker.io/library/'+tag}}]}).encode())
                add(archive,'blobs/'+root_digest.replace(':','/'),b'corrupt' if corrupt else root)
        return path,tag,config_digest,root_digest

    def test_legacy_config_identity_is_checked(self):
        path,tag,config,_=self.fixture()
        configs,roots=release.archive_identities(path,{tag})
        release.verify_identity({'Id':config},tag,configs,roots)
        with self.assertRaises(AssertionError):
            release.verify_identity({'Id':'sha256:wrong'},tag,configs,roots)

    def test_oci_descriptor_is_distinct_from_configuration_identity(self):
        path,tag,config,root=self.fixture(oci=True)
        configs,roots=release.archive_identities(path,{tag})
        self.assertNotEqual(config,root)
        release.verify_identity({'Id':root,'Descriptor':{'digest':root}},tag,configs,roots)
        with self.assertRaises(AssertionError):
            release.verify_identity({'Id':config,'Descriptor':{'digest':root}},tag,configs,roots)

    def test_corrupted_oci_descriptor_blob_is_rejected(self):
        path,tag,_,_=self.fixture(oci=True,corrupt=True)
        with self.assertRaises(AssertionError):
            release.archive_identities(path,{tag})

    def test_missing_service_image_is_rejected(self):
        path,tag,_,_=self.fixture()
        with self.assertRaises(AssertionError):
            release.archive_identities(path,{tag,'cityreport-ci-frontend:latest'})
