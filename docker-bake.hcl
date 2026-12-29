variable "PYTHON_VERSION" {
  default = "3.12"
}

variable "GIT_COMMIT" {
  default = ""
}

variable "GIT_REF" {
  default = ""
}

group "default" {
  targets = [
    "openmodmail",
    "openmodmail-pip",
    "openmodmail-supportutils",
    "openmodmail-supportutils-pip",
  ]
}

# Placeholder for docker/metadata-action target data
target "docker-metadata-action" {
  tags = []
}

target "_common" {
  context    = "."
  dockerfile = "Dockerfile"
  platforms  = ["linux/amd64", "linux/arm64"]
  args = {
    PYTHON_VERSION = PYTHON_VERSION
    GIT_COMMIT     = GIT_COMMIT
    GIT_REF        = GIT_REF
  }
}

target "openmodmail" {
  inherits = ["_common", "docker-metadata-action"]
  args = {
    INCLUDE_SUPPORTUTILS = "false"
    INCLUDE_PIP          = "false"
    IMAGE_VARIANT        = "default"
  }
}

target "openmodmail-pip" {
  inherits = ["_common", "docker-metadata-action"]
  args = {
    INCLUDE_SUPPORTUTILS = "false"
    INCLUDE_PIP          = "true"
    IMAGE_VARIANT        = "pip"
  }
}

target "openmodmail-supportutils" {
  inherits = ["_common", "docker-metadata-action"]
  args = {
    INCLUDE_SUPPORTUTILS = "true"
    INCLUDE_PIP          = "false"
    IMAGE_VARIANT        = "supportutils"
  }
}

target "openmodmail-supportutils-pip" {
  inherits = ["_common", "docker-metadata-action"]
  args = {
    INCLUDE_SUPPORTUTILS = "true"
    INCLUDE_PIP          = "true"
    IMAGE_VARIANT        = "supportutils-pip"
  }
}
