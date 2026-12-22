pipelineJob('libraflow-main-ci') {
    description('Automatic builds for application merges to main via libraflow-main-poll.timer.')
    disabled(System.getenv('LIBRAFLOW_POLL_MAIN') != 'true')
    logRotator { numToKeep(15); artifactNumToKeep(8) }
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
