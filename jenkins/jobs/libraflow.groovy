pipelineJob('libraflow-main-ci') {
    description('CI for the protected LibraFlow main branch. No deployment stages.')
    disabled(System.getenv('LIBRAFLOW_POLL_MAIN') != 'true')
    logRotator { numToKeep(15); artifactNumToKeep(8) }
    triggers { scm('H/5 * * * *') }
    definition {
        cpsScm {
            scm {
                git {
                    remote {
                        url('git@github.com:talhasifat/libraflow.git')
                        credentials('libraflow-github-read')
                    }
                    branch('*/main')
                }
            }
            scriptPath('Jenkinsfile')
            lightweight(false)
        }
    }
}
